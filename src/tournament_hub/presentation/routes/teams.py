import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.notifications import enqueue_notification
from tournament_hub.application.teams import RosterMember, TeamRosterPolicy
from tournament_hub.domain.enums import (
    InvitationStatus,
    NotificationChannel,
    NotificationEventType,
    TeamMemberRole,
)
from tournament_hub.domain.exceptions import TeamRosterFull, TeamRosterLocked
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Team, TeamInvitation, TeamMember, User
from tournament_hub.presentation.dependencies import current_claims, current_user_id
from tournament_hub.presentation.schemas import (
    RosterLockUpdate,
    TeamCreate,
    TeamInvitationCreate,
    TeamInvitationRead,
    TeamMemberRead,
    TeamRead,
)

router = APIRouter(prefix="/api/v1")
policy = TeamRosterPolicy()


async def _team_or_404(session: AsyncSession, team_id: UUID) -> Team:
    team = await session.get(Team, team_id)
    if team is None:
        raise HTTPException(404, "Team not found")
    return team


async def _members(session: AsyncSession, team_id: UUID) -> list[TeamMember]:
    return list(
        await session.scalars(
            select(TeamMember).where(TeamMember.team_id == team_id).order_by(TeamMember.created_at)
        )
    )


async def _require_management(
    session: AsyncSession,
    team: Team,
    user_id: UUID,
    claims: dict[str, object],
) -> None:
    if claims.get("role") in {"owner", "organizer"} or team.captain_id == user_id:
        return
    membership = await session.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team.id,
            TeamMember.user_id == user_id,
            TeamMember.role == TeamMemberRole.DEPUTY,
        )
    )
    if membership is None:
        raise HTTPException(403, "Captain or deputy role required")


def _policy_error(exc: Exception) -> HTTPException:
    if isinstance(exc, TeamRosterLocked):
        return HTTPException(409, str(exc))
    if isinstance(exc, TeamRosterFull):
        return HTTPException(409, str(exc))
    return HTTPException(409, str(exc))


@router.get("/teams", response_model=list[TeamRead])
async def list_teams(session: AsyncSession = Depends(get_session)) -> list[Team]:
    return list(await session.scalars(select(Team).order_by(Team.rating.desc(), Team.name)))


@router.post("/teams", response_model=TeamRead, status_code=201)
async def create_team(
    payload: TeamCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Team:
    if payload.captain_id != user_id and claims.get("role") not in {"owner", "organizer"}:
        raise HTTPException(403, "A player can only create a team for themselves")
    if await session.get(User, payload.captain_id) is None:
        raise HTTPException(404, "Captain not found")
    team = Team(**payload.model_dump())
    session.add(team)
    await session.flush()
    session.add(
        TeamMember(
            team_id=team.id,
            user_id=payload.captain_id,
            role=TeamMemberRole.CAPTAIN,
            is_substitute=False,
        )
    )
    add_audit_log(
        session,
        action="team.created",
        actor_id=user_id,
        details={"team_id": team.id, "name": team.name},
    )
    await session.commit()
    await session.refresh(team)
    return team


@router.get("/teams/{team_id}", response_model=TeamRead)
async def get_team(team_id: UUID, session: AsyncSession = Depends(get_session)) -> Team:
    return await _team_or_404(session, team_id)


@router.get("/teams/{team_id}/roster", response_model=list[TeamMemberRead])
async def get_roster(
    team_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[TeamMember]:
    await _team_or_404(session, team_id)
    return await _members(session, team_id)


@router.post(
    "/teams/{team_id}/invitations",
    response_model=TeamInvitationRead,
    status_code=201,
)
async def create_invitation(
    team_id: UUID,
    payload: TeamInvitationCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> TeamInvitation:
    team = await _team_or_404(session, team_id)
    await _require_management(session, team, user_id, claims)
    if payload.role == TeamMemberRole.CAPTAIN:
        raise HTTPException(422, "Captain role cannot be assigned through an invitation")
    if await session.get(User, payload.invited_user_id) is None:
        raise HTTPException(404, "Invited user not found")
    roster = await _members(session, team_id)
    try:
        policy.ensure_editable(team.roster_locked_at)
        policy.ensure_unique_user(
            [RosterMember(member.user_id, member.role) for member in roster],
            payload.invited_user_id,
        )
        policy.ensure_capacity(
            [RosterMember(member.user_id, member.role) for member in roster],
            payload.role,
            max_members=team.max_members,
            max_substitutes=team.max_substitutes,
        )
    except (TeamRosterLocked, TeamRosterFull, ValueError) as exc:
        raise _policy_error(exc) from exc
    pending = await session.scalar(
        select(TeamInvitation).where(
            TeamInvitation.team_id == team_id,
            TeamInvitation.invited_user_id == payload.invited_user_id,
            TeamInvitation.status == InvitationStatus.PENDING,
        )
    )
    if pending is not None:
        raise HTTPException(409, "An active invitation already exists")
    invitation = TeamInvitation(
        token=secrets.token_urlsafe(24),
        team_id=team_id,
        invited_user_id=payload.invited_user_id,
        created_by_id=user_id,
        role=payload.role,
        expires_at=datetime.now(UTC) + timedelta(hours=payload.expires_in_hours),
    )
    session.add(invitation)
    await enqueue_notification(
        session,
        user_id=payload.invited_user_id,
        channel=NotificationChannel.DISCORD,
        event_type=NotificationEventType.TEAM_UPDATE,
        subject=f"team-invitation:{invitation.id}",
        payload={
            "subject": "Приглашение в команду",
            "message": f"👥 Вас пригласили в команду {team.name} [{team.tag}]",
            "team_id": str(team.id),
            "invitation_token": invitation.token,
        },
    )
    add_audit_log(
        session,
        action="team.invitation.created",
        actor_id=user_id,
        details={
            "team_id": team_id,
            "invited_user_id": payload.invited_user_id,
            "role": payload.role,
        },
    )
    await session.commit()
    await session.refresh(invitation)
    return invitation


@router.get("/me/team-invitations", response_model=list[TeamInvitationRead])
async def my_invitations(
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[TeamInvitation]:
    return list(
        await session.scalars(
            select(TeamInvitation)
            .where(TeamInvitation.invited_user_id == user_id)
            .order_by(TeamInvitation.created_at.desc())
        )
    )


@router.post("/team-invitations/{token}/{action}", response_model=TeamInvitationRead)
async def decide_invitation(
    token: str,
    action: str,
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> TeamInvitation:
    invitation = await session.scalar(select(TeamInvitation).where(TeamInvitation.token == token))
    if invitation is None or invitation.invited_user_id != user_id:
        raise HTTPException(404, "Invitation not found")
    if invitation.status != InvitationStatus.PENDING:
        raise HTTPException(409, "Invitation is no longer pending")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        invitation.status = InvitationStatus.EXPIRED
        await session.commit()
        raise HTTPException(410, "Invitation has expired")
    if action == "decline":
        invitation.status = InvitationStatus.DECLINED
    elif action == "accept":
        team = await _team_or_404(session, invitation.team_id)
        roster = await _members(session, team.id)
        try:
            policy.ensure_editable(team.roster_locked_at)
            policy.ensure_unique_user(
                [RosterMember(member.user_id, member.role) for member in roster],
                user_id,
            )
            policy.ensure_capacity(
                [RosterMember(member.user_id, member.role) for member in roster],
                invitation.role,
                max_members=team.max_members,
                max_substitutes=team.max_substitutes,
            )
        except (TeamRosterLocked, TeamRosterFull, ValueError) as exc:
            raise _policy_error(exc) from exc
        session.add(
            TeamMember(
                team_id=team.id,
                user_id=user_id,
                role=invitation.role,
                is_substitute=invitation.role == TeamMemberRole.SUBSTITUTE,
            )
        )
        invitation.status = InvitationStatus.ACCEPTED
    else:
        raise HTTPException(404, "Unknown invitation action")
    add_audit_log(
        session,
        action=f"team.invitation.{invitation.status.value}",
        actor_id=user_id,
        details={"team_id": invitation.team_id, "invitation_id": invitation.id},
    )
    await session.commit()
    await session.refresh(invitation)
    return invitation


@router.delete("/teams/{team_id}/members/{member_user_id}", status_code=204)
async def remove_member(
    team_id: UUID,
    member_user_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    team = await _team_or_404(session, team_id)
    await _require_management(session, team, user_id, claims)
    if member_user_id == team.captain_id:
        raise HTTPException(409, "Captain cannot be removed from the roster")
    try:
        policy.ensure_editable(team.roster_locked_at)
    except TeamRosterLocked as exc:
        raise _policy_error(exc) from exc
    member = await session.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == member_user_id,
        )
    )
    if member is None:
        raise HTTPException(404, "Team member not found")
    await session.delete(member)
    add_audit_log(
        session,
        action="team.member.removed",
        actor_id=user_id,
        details={"team_id": team_id, "removed_user_id": member_user_id},
    )
    await session.commit()


@router.put("/teams/{team_id}/roster-lock", response_model=TeamRead)
async def update_roster_lock(
    team_id: UUID,
    payload: RosterLockUpdate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Team:
    team = await _team_or_404(session, team_id)
    await _require_management(session, team, user_id, claims)
    team.roster_locked_at = payload.locked_at
    add_audit_log(
        session,
        action="team.roster_lock.updated",
        actor_id=user_id,
        details={"team_id": team_id, "locked_at": payload.locked_at},
    )
    await session.commit()
    await session.refresh(team)
    return team
