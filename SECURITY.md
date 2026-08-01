# 🛡️ Политика безопасности

## Сообщение об уязвимости

Не публикуйте сведения об уязвимости в открытом issue. Свяжитесь с владельцем репозитория через приватный канал GitHub.

Укажите:

- затронутую версию;
- шаги воспроизведения;
- возможное влияние;
- безопасный вариант исправления.

## Базовые правила

- не храните `.env`, токены, cookie и приватные ключи в репозитории;
- меняйте `APP_SECRET_KEY` перед публичным запуском;
- ограничивайте CORS конкретными доменами;
- используйте HTTPS и secure-cookie в production;
- регулярно обновляйте зависимости и образы Docker;
- выдавайте Discord-боту только необходимые permissions.

## Discord OAuth2 v0.4

- OAuth `state` одноразовый и имеет TTL;
- redirect URI принимается только из allowlist;
- Discord access token не сохраняется;
- access и refresh tokens не передаются через URL;
- refresh token хранится только как SHA-256 hash;
- auth cookies используют HttpOnly и SameSite=Lax;
- в production обязателен `AUTH_COOKIE_SECURE=true`.

## Discord Automation

Боту не требуется `Administrator`. Роль бота должна находиться выше управляемых ролей. Tournament Hub не пытается изменить роли выше своей максимальной роли и не открывает match-room посторонним участникам.

## Delivery

Логи не должны включать bot tokens, SMTP credentials или полное содержимое приватных сообщений. Permanent delivery errors переводятся в dead-letter без бесконечных повторов.
