# Broadcast Reliability security boundary

Tournament Hub separates authenticated production state from public overlay state.

## Authenticated production data

The reliability console may return:

- ingest or watch URL configured for a destination;
- destination priority and provider metadata;
- VOD provider metadata and sync errors;
- clip provider job IDs and processing errors;
- production report counters;
- user IDs required for audit and assignment workflows.

This data requires assignment-level production access. Observers are read-only; lead referees, assistant referees and producers can write only for their assigned match. Owners and organizers retain administrative access.

## Public overlay data

The public branded overlay is restricted to:

- match and overlay identifiers;
- safe theme, layout and color tokens;
- logo URL and sponsor text;
- team names, tags and score;
- live state and active duration;
- destination platform, label, status and health indicator.

It does not expose:

- stream or ingest URLs;
- destination provider metadata;
- VOD metadata or provider credentials;
- crew notes or user/creator UUIDs;
- SLA details;
- audit entries;
- private replay markers.

## Provider adapters

Provider OAuth tokens, signing secrets and refresh credentials must remain inside the adapter or secret manager. VOD sync and clip callbacks send only provider-neutral metadata to Tournament Hub.

## Audit coverage

The following actions are recorded:

- destination creation and health changes;
- manual and automatic failover;
- VOD synchronization;
- clip queue and status updates;
- overlay template creation and binding;
- production report generation.

## Recommended deployment controls

- terminate TLS before the API and web frontend;
- keep Redis and PostgreSQL on private networks;
- use distinct provider credentials per environment;
- restrict adapter callback access at the reverse proxy;
- rotate bot, OAuth and provider secrets regularly;
- avoid storing real stream keys inside `destination_data`;
- review public overlay responses after every schema change.
