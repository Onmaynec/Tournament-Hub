import pytest

from tournament_hub.application.oauth import (
    MemoryOAuthStateStore,
    OAuthStateService,
    hash_refresh_token,
    new_refresh_token,
)
from tournament_hub.domain.exceptions import InvalidLinkCode


@pytest.mark.asyncio
async def test_oauth_state_is_one_time() -> None:
    service = OAuthStateService(
        MemoryOAuthStateStore(),
        allowed_redirects={"http://localhost"},
    )
    state = await service.issue("http://localhost")
    payload = await service.consume(state)
    assert payload.redirect_uri == "http://localhost"
    with pytest.raises(InvalidLinkCode):
        await service.consume(state)


@pytest.mark.asyncio
async def test_oauth_rejects_unknown_redirect() -> None:
    service = OAuthStateService(
        MemoryOAuthStateStore(),
        allowed_redirects={"http://localhost"},
    )
    with pytest.raises(ValueError, match="not allowed"):
        await service.issue("https://evil.example")


def test_refresh_tokens_are_random_and_hashed() -> None:
    first = new_refresh_token()
    second = new_refresh_token()
    assert first != second
    assert len(hash_refresh_token(first)) == 64
    assert hash_refresh_token(first) != first
