# Broadcast Reliability API examples

Примеры ниже предполагают авторизованную session cookie или access token пользователя с production-доступом к матчу.

```bash
export API=http://localhost:8000/api/v1
export MATCH_ID=<MATCH_UUID>
export TOURNAMENT_ID=<TOURNAMENT_UUID>
export TOKEN=<ACCESS_TOKEN>
```

## Primary Twitch destination

```bash
curl -X POST "$API/matches/$MATCH_ID/broadcast-destinations" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "platform": "twitch",
    "label": "Twitch Primary",
    "stream_url": "rtmps://live.example.invalid/app/stream-key",
    "priority": 10,
    "status": "live",
    "is_enabled": true,
    "is_primary": true,
    "destination_data": {"region": "eu-west"}
  }'
```

## Standby YouTube destination

```bash
curl -X POST "$API/matches/$MATCH_ID/broadcast-destinations" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "platform": "youtube",
    "label": "YouTube Backup",
    "stream_url": "rtmps://backup.example.invalid/live2/stream-key",
    "priority": 20,
    "status": "standby",
    "is_enabled": true,
    "is_primary": false,
    "destination_data": {"region": "eu-central"}
  }'
```

## Health failure with automatic failover

```bash
curl -X PUT "$API/broadcast-destinations/<PRIMARY_DESTINATION_UUID>/health" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "status": "failed",
    "health_score": 0,
    "auto_failover": true,
    "note": "Encoder stopped publishing"
  }'
```

Tournament Hub selects the enabled healthy standby destination with the best priority and synchronizes it to the legacy match broadcast.

## Manual failover

Automatic selection:

```bash
curl -X POST "$API/matches/$MATCH_ID/broadcast-failover" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"destination_id": null, "note": "Planned provider maintenance"}'
```

Explicit destination:

```bash
curl -X POST "$API/matches/$MATCH_ID/broadcast-failover" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "destination_id": "<DESTINATION_UUID>",
    "note": "Switch to regional backup"
  }'
```

## Synchronize a VOD

```bash
curl -X POST "$API/matches/$MATCH_ID/vod-assets/sync" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "youtube",
    "external_id": "video-123",
    "vod_url": "https://video.example.invalid/watch/video-123",
    "title": "Grand Final VOD",
    "duration_seconds": 7420,
    "sync_status": "synced",
    "sync_error": "",
    "provider_data": {"language": "ru"}
  }'
```

Provider credentials and access tokens must remain inside the adapter. The API stores only safe VOD metadata.

## Queue a clip from a replay marker

```bash
curl -X POST "$API/matches/$MATCH_ID/clip-exports" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "marker_id": "<REPLAY_MARKER_UUID>",
    "vod_asset_id": "<VOD_ASSET_UUID>",
    "pre_roll_seconds": 8,
    "post_roll_seconds": 12
  }'
```

Update the provider job:

```bash
curl -X PUT "$API/clip-exports/<CLIP_UUID>" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "status": "ready",
    "clip_url": "https://clips.example.invalid/final-highlight",
    "provider_job_id": "job-456",
    "error": ""
  }'
```

## Create a branded overlay template

```bash
curl -X POST "$API/tournaments/$TOURNAMENT_ID/overlay-templates" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Finals Cyan",
    "slug": "finals-cyan",
    "theme": "dark",
    "layout": "scorebar",
    "primary_color": "#0f172a",
    "accent_color": "#22d3ee",
    "text_color": "#f8fafc",
    "logo_url": "https://cdn.example.invalid/tournament-logo.png",
    "sponsor_text": "Presented by Example",
    "is_default": true
  }'
```

Bind it to a match:

```bash
curl -X PUT "$API/matches/$MATCH_ID/overlay-template" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"template_id": "<TEMPLATE_UUID>"}'
```

OBS/vMix browser source:

```text
http://localhost/overlay.html?slug=<OVERLAY_SLUG>
```

The public overlay response does not expose ingest URLs, destination metadata, crew notes, SLA internals or audit data.

## Generate a production report

After the match or live session ends:

```bash
curl -X POST "$API/matches/$MATCH_ID/production-report" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Read the latest version:

```bash
curl "$API/matches/$MATCH_ID/production-report" \
  -H "Authorization: Bearer $TOKEN"
```
