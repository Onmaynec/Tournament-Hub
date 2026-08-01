from datetime import UTC, datetime, timedelta

import pytest

from tournament_hub.application.wizards import WizardSession
from tournament_hub.domain.enums import WizardKind, WizardStatus


def test_wizard_advances_and_completes() -> None:
    wizard = WizardSession(owner_key="telegram:1", kind=WizardKind.TEAM, step="name")
    wizard.advance("tag", name="Nova")
    wizard.advance("confirm", tag="NOVA")
    assert wizard.complete() == {"name": "Nova", "tag": "NOVA"}
    assert wizard.status == WizardStatus.COMPLETED


def test_cancelled_wizard_cannot_advance() -> None:
    wizard = WizardSession(owner_key="discord:1", kind=WizardKind.TOURNAMENT, step="name")
    wizard.cancel()
    with pytest.raises(ValueError, match="cancelled"):
        wizard.advance("slug", name="Cup")


def test_expired_wizard_is_detected() -> None:
    wizard = WizardSession(
        owner_key="telegram:2",
        kind=WizardKind.TEAM,
        step="name",
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    with pytest.raises(ValueError, match="expired"):
        wizard.ensure_active()
    assert wizard.status == WizardStatus.EXPIRED
