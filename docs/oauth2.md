# 🔐 Discord OAuth2

v0.4 добавляет production-вход в web-панель через Discord Authorization Code flow.

## Поток входа

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant Redis
    participant Discord
    participant DB

    Browser->>API: GET /auth/discord/login?redirect_uri=...
    API->>Redis: сохранить одноразовый state с TTL
    API-->>Browser: redirect на Discord
    Discord-->>API: callback code + state
    API->>Redis: GETDEL state
    API->>Discord: exchange code
    API->>Discord: GET /users/@me
    API->>DB: найти/создать UserIdentity
    API->>DB: создать RefreshSession
    API-->>Browser: HttpOnly cookies + безопасный redirect
```

## Endpoints

```text
GET  /api/v1/auth/discord/login
GET  /api/v1/auth/discord/callback
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET  /api/v1/auth/session
```

## Cookies

- `th_access` — короткоживущий access JWT;
- `th_refresh` — случайный opaque token;
- оба cookie имеют `HttpOnly`;
- refresh cookie ограничен путём `/api/v1/auth`;
- refresh token хранится в БД только в виде SHA-256 hash;
- при refresh старая сессия отзывается и создаётся новая.

В production установите:

```dotenv
AUTH_COOKIE_SECURE=true
AUTH_COOKIE_DOMAIN=tournaments.example.com
```

## Защита

- `state` одноразовый и хранится в Redis;
- допустимые redirect URI задаются через `OAUTH_ALLOWED_REDIRECTS`;
- Discord access token используется только для получения профиля и не сохраняется;
- токены не передаются через query string после callback;
- callback не принимает произвольный frontend redirect;
- logout отзывает refresh session.
