from uuid import uuid4

import pytest

from tournament_hub.application.identity import LinkCodeService, MemoryLinkCodeStore
from tournament_hub.domain.enums import IdentityPlatform
from tournament_hub.domain.exceptions import InvalidLinkCode


@pytest.mark.asyncio
async def test_link_code_is_single_use() -> None:
    user_id = uuid4()
    service = LinkCodeService(MemoryLinkCodeStore())
    code = await service.issue(
        user_id,
        IdentityPlatform.TELEGRAM,
        IdentityPlatform.DISCORD,
    )

    payload = await service.consume(code, IdentityPlatform.DISCORD)
    assert payload.user_id == user_id

    with pytest.raises(InvalidLinkCode):
        await service.consume(code, IdentityPlatform.DISCORD)


@pytest.mark.asyncio
async def test_link_code_rejects_wrong_platform_and_is_consumed() -> None:
    service = LinkCodeService(MemoryLinkCodeStore())
    code = await service.issue(
        uuid4(),
        IdentityPlatform.TELEGRAM,
        IdentityPlatform.DISCORD,
    )

    with pytest.raises(InvalidLinkCode):
        await service.consume(code, IdentityPlatform.EMAIL)
    with pytest.raises(InvalidLinkCode):
        await service.consume(code, IdentityPlatform.DISCORD)


@pytest.mark.asyncio
async def test_link_code_rejects_same_source_and_target() -> None:
    service = LinkCodeService(MemoryLinkCodeStore())
    with pytest.raises(ValueError):
        await service.issue(
            uuid4(),
            IdentityPlatform.TELEGRAM,
            IdentityPlatform.TELEGRAM,
        )
