# 🏗️ Архитектура Tournament Hub v0.3

## Цели

- одна бизнес-логика для API, Telegram, Discord и Web;
- расширяемые турнирные форматы;
- отсутствие алгоритмов в обработчиках ботов;
- асинхронный I/O;
- воспроизводимость сеток;
- безопасное повторное выполнение progression.

## Компоненты

```mermaid
flowchart TB
    subgraph Clients
        Telegram
        Discord
        Organizer[Organizer Web]
        Public[Public Web]
    end

    Clients --> FastAPI
    FastAPI --> Routes[Presentation Routers]
    Routes --> Services[Application Services]
    Services --> Domain[Domain Algorithms]
    Services --> SQLAlchemy
    SQLAlchemy --> PostgreSQL
    FastAPI --> Redis
    FastAPI --> WebSocket
```

## Domain

Содержит чистые структуры и генераторы:

- `SeedingService`;
- `SingleEliminationGenerator`;
- `DoubleEliminationGenerator`;
- `round_robin_pairs`;
- `BracketMatch`.

Domain не зависит от FastAPI и SQLAlchemy.

## Application

- `BracketGenerator` — Strategy facade;
- `progress_completed_match` — переходы результата;
- `settle_automatic_progression` — BYE и недостижимые узлы;
- `StandingsService` — Round Robin таблица;
- `RatingService` — ELO;
- export services — CSV, JSON и XLSX.

## Infrastructure

- async SQLAlchemy engine;
- PostgreSQL-модели;
- Redis configuration;
- JWT utilities;
- Pydantic Settings.

## Presentation

Routers разделены по ответственности:

- `system.py` — health, metrics, users, dev auth, WebSocket;
- `tournaments.py` — команды, регистрации, сетки, standings, public API;
- `matches.py` — результаты, споры, рейтинг;
- `seasons.py` — сезоны и сезонная таблица;
- `exports.py` — выгрузка файлов.

## Транзакционная модель

Результат матча обрабатывается в одной транзакции:

1. проверяется участник;
2. сохраняется submission;
3. сравниваются два результата;
4. завершается матч или открывается конфликт;
5. выполняется progression;
6. разрешаются BYE;
7. рассчитывается ELO;
8. создаётся rating history;
9. публикуется WebSocket-событие.

## 🔗 Identity & Team layer — v0.3

```mermaid
flowchart LR
    TG[Telegram /link] --> IR[Integration Router]
    DC[Discord /link] --> IR
    IR --> LC[LinkCodeService]
    LC --> R[(Redis GETDEL)]
    IR --> UI[(UserIdentity)]
    API[Teams API] --> RP[TeamRosterPolicy]
    RP --> TM[(TeamMember)]
    API --> INV[(TeamInvitation)]
    API --> AUD[(AuditLog)]
```

`LinkCodeService` и `TeamRosterPolicy` являются чистыми application-компонентами. FastAPI routers отвечают только за authentication, persistence и преобразование ошибок в HTTP.
