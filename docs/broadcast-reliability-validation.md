# Broadcast Reliability validation checklist

Use this checklist before enabling v0.9 for a live tournament.

## Scheduler

- start at least two delivery worker instances;
- confirm only one worker acquires the SLA Redis lock per interval;
- verify `tournament_hub_sla_scans_total` increases;
- create a late check-in condition and confirm one alert is opened;
- repeat scans and confirm the existing alert is updated, not duplicated;
- recover the condition and confirm the alert is automatically resolved.

## Broadcast failover

- configure one primary and two standby destinations;
- set different priority and health values;
- fail the primary with `auto_failover=true`;
- confirm the best healthy standby becomes primary;
- confirm the old destination is marked failed;
- confirm the legacy match broadcast points at the new primary;
- verify audit log and WebSocket events.

## VOD and clips

- synchronize a VOD with a known duration;
- create replay markers near the beginning, middle and end;
- queue clips and verify pre-roll/post-roll remain inside VOD boundaries;
- update jobs through queued, processing and ready states;
- verify failed provider jobs preserve a useful error message.

## Overlay security

- bind a branded template to the match;
- open `/overlay.html?slug=<OVERLAY_SLUG>` without authentication;
- confirm theme, layout, logo and sponsor text render correctly;
- confirm the public response does not include stream URLs, destination metadata, crew notes, SLA details or audit fields;
- verify WebSocket refresh after score, marker, failover and template changes.

## Production report

- attempt report generation before match end and expect HTTP 409;
- end the live session;
- generate a report and confirm version `1`;
- generate another report and confirm the version increments;
- validate duration, incidents, SLA, crew, handoff, destination, VOD and clip counters;
- confirm grade and summary are deterministic for the same data.
