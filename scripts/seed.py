import asyncio
from uuid import uuid4

from tournament_hub.domain.enums import UserRole
from tournament_hub.infrastructure.database import Base, SessionFactory, engine
from tournament_hub.infrastructure.models import Team, User


async def seed() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with SessionFactory() as session:
        organizer = User(display_name="Demo Organizer", role=UserRole.ORGANIZER)
        session.add(organizer)
        await session.flush()
        for index in range(1, 9):
            captain = User(display_name=f"Captain {index}", role=UserRole.CAPTAIN)
            session.add(captain)
            await session.flush()
            session.add(Team(name=f"Demo Team {index}", tag=f"DT{index}", captain_id=captain.id))
        await session.commit()
    print(f"Seed complete. Organizer ID: {organizer.id or uuid4()}")


if __name__ == "__main__":
    asyncio.run(seed())
