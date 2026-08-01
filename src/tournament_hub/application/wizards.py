from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from tournament_hub.domain.enums import WizardKind, WizardStatus


@dataclass(slots=True)
class WizardSession:
    owner_key: str
    kind: WizardKind
    step: str
    data: dict[str, Any] = field(default_factory=dict)
    status: WizardStatus = WizardStatus.ACTIVE
    expires_at: datetime = field(default_factory=lambda: datetime.now(UTC) + timedelta(minutes=20))

    def ensure_active(self, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        if current >= self.expires_at:
            self.status = WizardStatus.EXPIRED
        if self.status != WizardStatus.ACTIVE:
            raise ValueError(f"Wizard is {self.status}")

    def advance(self, step: str, **values: Any) -> None:
        self.ensure_active()
        self.data.update(values)
        self.step = step

    def complete(self) -> dict[str, Any]:
        self.ensure_active()
        self.status = WizardStatus.COMPLETED
        return dict(self.data)

    def cancel(self) -> None:
        self.ensure_active()
        self.status = WizardStatus.CANCELLED
