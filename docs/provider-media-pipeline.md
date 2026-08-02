# Provider Gateway & Media Pipeline

Tournament Hub v0.10 adds a signed server-to-server gateway and moves clip processing out of the API process.

## Components

- `POST /api/v1/provider-webhooks/{provider}` — signed provider events;
- `apps.clip_worker.main` — dedicated clip queue consumer;
- `ProviderAdapterRegistry` — provider-neutral extension SDK;
- `GET /api/v1/matches/{id}/provider-events` — safe receipt history;
- `GET /api/v1/matches/{id}/production-report.csv`;
- `GET /api/v1/matches/{id}/production-report.pdf`;
- `/media.html?id=<MATCH_UUID>` — operator console.

## Webhook signature

Every request must contain:

```text
X-Tournament-Hub-Event-Id: provider-event-123
X-Tournament-Hub-Timestamp: 1785664800
X-Tournament-Hub-Signature: sha256=<hex digest>
```

The signed message is:

```text
<unix timestamp>.<raw request body>
```

Signature algorithm:

```python
import hashlib
import hmac

message = timestamp.encode() + b"." + raw_body
signature = "sha256=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
```

Verification uses constant-time comparison. Requests outside `PROVIDER_WEBHOOK_TOLERANCE_SECONDS` are rejected to prevent replay attacks.

## Supported events

### VOD synchronized

```json
{
  "type": "vod.synced",
  "match_id": "00000000-0000-0000-0000-000000000001",
  "external_id": "video-123",
  "vod_url": "https://video.example/vod/123",
  "title": "Grand Final",
  "duration_seconds": 5400
}
```

### Clip processing

```json
{
  "type": "clip.processing",
  "match_id": "00000000-0000-0000-0000-000000000001",
  "clip_id": "00000000-0000-0000-0000-000000000002",
  "provider_job_id": "job-123"
}
```

### Clip ready

```json
{
  "type": "clip.ready",
  "match_id": "00000000-0000-0000-0000-000000000001",
  "clip_id": "00000000-0000-0000-0000-000000000002",
  "provider_job_id": "job-123",
  "clip_url": "https://video.example/clips/123"
}
```

### Clip failed

```json
{
  "type": "clip.failed",
  "match_id": "00000000-0000-0000-0000-000000000001",
  "clip_id": "00000000-0000-0000-0000-000000000002",
  "provider_job_id": "job-123",
  "error": "Provider rejected the requested window"
}
```

### Broadcast health

```json
{
  "type": "broadcast.health",
  "match_id": "00000000-0000-0000-0000-000000000001",
  "destination_id": "00000000-0000-0000-0000-000000000003",
  "status": "failed",
  "health_score": 0
}
```

A failed primary destination triggers the existing priority and health-score failover rules.

## Idempotency and storage

The pair `(provider, event_id)` is unique. Repeated successful events return the existing receipt and do not apply the mutation twice. A previously failed receipt can be delivered again with the same event ID and is reprocessed.

Tournament Hub stores only:

- payload SHA-256;
- provider, event ID and event type;
- safe allowlisted fields;
- processing status and error;
- linked match and object IDs.

Raw bodies, access tokens, authorization headers and nested provider credentials are not persisted.

## Clip worker lifecycle

1. The API creates a `queued` clip export.
2. A clip worker claims one due job with `FOR UPDATE SKIP LOCKED`.
3. The worker writes its lease owner and timestamp.
4. The registered adapter receives a `ClipDispatchRequest`.
5. A custom adapter can finish immediately.
6. Remote adapters return `processing` and wait for a signed provider webhook.
7. Dispatch failures use exponential backoff.
8. A stale processing lease without a provider job ID can be reclaimed.
9. The job becomes permanently `failed` after `CLIP_WORKER_MAX_ATTEMPTS`.

## Adapter SDK

An extension module exposes one function:

```python
from tournament_hub.application.provider_gateway import ProviderAdapterRegistry


def register_adapters(registry: ProviderAdapterRegistry) -> None:
    registry.register(MyYouTubeAdapter())
```

Enable modules through a comma-separated setting:

```dotenv
PROVIDER_ADAPTER_MODULES=my_project.youtube,my_project.twitch
```

Adapter contract:

```python
class MyYouTubeAdapter:
    provider = VodProvider.YOUTUBE
    name = "my-project.youtube-v1"

    async def dispatch_clip(self, request: ClipDispatchRequest) -> ClipDispatchResult:
        return ClipDispatchResult(
            status=ClipExportStatus.PROCESSING,
            adapter_name=self.name,
            provider_job_id="remote-job-id",
        )
```

The adapter must not write database state directly. Completion arrives through the signed webhook gateway.

## Environment

```dotenv
PROVIDER_WEBHOOK_SECRET_TWITCH=
PROVIDER_WEBHOOK_SECRET_YOUTUBE=
PROVIDER_WEBHOOK_SECRET_KICK=
PROVIDER_WEBHOOK_SECRET_VK=
PROVIDER_WEBHOOK_SECRET_CUSTOM=
PROVIDER_WEBHOOK_TOLERANCE_SECONDS=300
PROVIDER_ADAPTER_MODULES=
CLIP_WORKER_POLL_SECONDS=3
CLIP_WORKER_MAX_ATTEMPTS=5
CLIP_WORKER_LEASE_SECONDS=60
CLIP_WORKER_RETRY_BASE_SECONDS=5
```

Generate independent random secrets for every provider. Do not reuse the JWT or bot service secret.

## Run

Docker Compose starts the API, notification/SLA worker and clip worker:

```bash
docker compose up --build
```

Manual worker launch:

```bash
python -m apps.clip_worker.main
```

## Metrics

```text
tournament_hub_clip_worker_processed_total
tournament_hub_clip_worker_failures_total
tournament_hub_clip_worker_queue_depth
tournament_hub_clip_worker_last_heartbeat_timestamp
```

## Production report exports

CSV is UTF-8 with BOM for spreadsheet compatibility. PDF is generated locally without an external rendering service. Both endpoints require the same production-level read access as the reliability console.
