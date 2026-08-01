import asyncio
from datetime import UTC, datetime

from sqlalchemy import select

from tournament_hub.application.brackets import BracketGenerator
from tournament_hub.domain.enums import (
    IdentityPlatform,
    MatchStatus,
    NotificationChannel,
    RegistrationStatus,
    SeasonStatus,
    TeamMemberRole,
    TournamentFormat,
    TournamentStatus,
    UserRole,
)
from tournament_hub.infrastructure.database import Base, SessionFactory, engine
from tournament_hub.infrastructure.models import (
    DiscordGuildConfig,
    Match,
    NotificationPreference,
    Registration,
    Season,
    Team,
    TeamMember,
    Tournament,
    User,
    UserIdentity,
)


async def seed() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with SessionFactory() as session:
        existing = await session.scalar(select(User).where(User.display_name == "Demo Organizer"))
        if existing is not None:
            print(f"Demo data already exists. Organizer ID: {existing.id}")
            return

        organizer = User(display_name="Demo Organizer", role=UserRole.ORGANIZER)
        session.add(organizer)
        await session.flush()
        session.add_all(
            [
                UserIdentity(
                    user_id=organizer.id,
                    platform=IdentityPlatform.TELEGRAM,
                    external_id="demo-organizer-telegram",
                    username="demo_organizer",
                ),
                NotificationPreference(
                    user_id=organizer.id,
                    channel=NotificationChannel.TELEGRAM,
                ),
            ]
        )

        teams: list[Team] = []
        for index in range(1, 9):
            captain = User(display_name=f"Captain {index}", role=UserRole.CAPTAIN)
            session.add(captain)
            await session.flush()
            team = Team(name=f"Demo Team {index}", tag=f"DT{index}", captain_id=captain.id)
            session.add(team)
            await session.flush()
            session.add_all(
                [
                    TeamMember(
                        team_id=team.id,
                        user_id=captain.id,
                        role=TeamMemberRole.CAPTAIN,
                    ),
                    UserIdentity(
                        user_id=captain.id,
                        platform=IdentityPlatform.DISCORD,
                        external_id=f"demo-captain-{index}",
                        username=f"captain{index}",
                    ),
                ]
            )
            teams.append(team)
        await session.flush()

        season = Season(
            name="Demo Season 2026",
            game="Counter-Strike 2",
            status=SeasonStatus.ACTIVE,
            starts_at=datetime(2026, 7, 1, tzinfo=UTC),
            ends_at=datetime(2026, 9, 30, 23, 59, tzinfo=UTC),
        )
        session.add(season)
        await session.flush()

        tournament = Tournament(
            name="Tournament Hub Demo League",
            slug="tournament-hub-demo-league",
            description="Демонстрационный Round Robin турнир версии 0.4.",
            game="Counter-Strike 2",
            format=TournamentFormat.ROUND_ROBIN,
            status=TournamentStatus.BRACKET_READY,
            organizer_id=organizer.id,
            season_id=season.id,
            max_participants=8,
        )
        session.add(tournament)
        await session.flush()
        session.add(
            DiscordGuildConfig(
                tournament_id=tournament.id,
                guild_id="000000000000000001",
                archive_mode="archive",
                enabled=False,
            )
        )

        generator = BracketGenerator()
        seeded = generator.seed(
            tournament.format,
            [(team.id, team.name) for team in teams],
            random_seed=2026,
        )
        seed_by_team = {participant.id: participant.seed for participant in seeded}
        for team in teams:
            session.add(
                Registration(
                    tournament_id=tournament.id,
                    team_id=team.id,
                    status=RegistrationStatus.APPROVED,
                    checked_in=True,
                    seed=seed_by_team[team.id],
                )
            )

        for node in generator.generate(tournament.format, seeded):
            session.add(
                Match(
                    tournament_id=tournament.id,
                    number=node.number,
                    round_number=node.round_number,
                    bracket_stage=node.bracket_stage,
                    participant_a_id=node.slot_a,
                    participant_b_id=node.slot_b,
                    next_match_number=node.next_match_number,
                    next_slot=node.next_slot,
                    loser_next_match_number=node.loser_next_match_number,
                    loser_next_slot=node.loser_next_slot,
                    status=(
                        MatchStatus.READY
                        if node.slot_a is not None and node.slot_b is not None
                        else MatchStatus.TECHNICAL_WIN
                    ),
                    winner_id=node.slot_a if node.is_bye else None,
                )
            )

        await session.commit()
        print(f"Seed complete. Organizer ID: {organizer.id}")
        print(f"Public demo: /tournaments/{tournament.slug}")


if __name__ == "__main__":
    asyncio.run(seed())
