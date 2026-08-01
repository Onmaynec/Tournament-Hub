from datetime import UTC, datetime
from uuid import uuid4

from tournament_hub.application.delivery import (
    DeliveryEnvelope,
    RetryPolicy,
    build_idempotency_key,
    preference_allows,
)
from tournament_hub.domain.enums import NotificationChannel, NotificationEventType


def test_delivery_envelope_round_trip() -> None:
    envelope = DeliveryEnvelope(
        outbox_id=uuid4(),
        event_type=NotificationEventType.MATCH_REMINDER,
        channel=NotificationChannel.DISCORD,
        user_id=uuid4(),
        payload={"message": "Матч начинается", "round": 2},
    )
    restored = DeliveryEnvelope.loads(envelope.dumps())
    assert restored == envelope


def test_idempotency_key_is_stable_and_recipient_specific() -> None:
    recipient = uuid4()
    first = build_idempotency_key(
        NotificationEventType.TEAM_UPDATE,
        "invite:42",
        recipient,
        1,
    )
    second = build_idempotency_key(
        NotificationEventType.TEAM_UPDATE,
        "invite:42",
        recipient,
        1,
    )
    other = build_idempotency_key(
        NotificationEventType.TEAM_UPDATE,
        "invite:42",
        uuid4(),
        1,
    )
    assert first == second
    assert first != other


def test_retry_policy_uses_exponential_backoff() -> None:
    policy = RetryPolicy(max_attempts=4, base_seconds=10)
    before = datetime.now(UTC)
    first = policy.decide(1)
    third = policy.decide(3)
    assert first.retry is True
    assert third.retry is True
    assert first.next_attempt_at is not None
    assert third.next_attempt_at is not None
    assert (first.next_attempt_at - before).total_seconds() >= 9
    assert (third.next_attempt_at - before).total_seconds() >= 39
    assert policy.decide(4).retry is False
    assert policy.decide(1, permanent=True).retry is False


def test_preferences_filter_categories() -> None:
    class Preference:
        team_updates = False
        tournament_updates = True
        match_reminders = True
        dispute_updates = False

    preference = Preference()
    assert not preference_allows(NotificationEventType.TEAM_UPDATE, preference)
    assert preference_allows(NotificationEventType.MATCH_REMINDER, preference)
    assert not preference_allows(NotificationEventType.DISPUTE_UPDATE, preference)
    assert preference_allows(NotificationEventType.DISCORD_AUTOMATION, preference)
