# ChatGPT subscription analysis for the private pilot

This optional worker analyzes accepted Zoom lessons using the official Codex CLI
signed in with ChatGPT. It does not require `OPENAI_API_KEY`. Subscription usage
limits apply. The normal API-based backend remains available as a separate mode.

## Server setup

First follow `deployment-vps.md` to build the backend image and start PostgreSQL,
the backend and the HTTPS reverse proxy. Install the official Linux Codex CLI
at `/usr/local/bin/codex` following https://learn.chatgpt.com/docs/cli. The pilot
was verified with Codex CLI 0.174.0 on Debian 12 amd64.

Create a separate service user and sign in interactively:

```bash
useradd --system --create-home --home-dir /var/lib/tutor-analyzer --shell /bin/bash tutor-analyzer
install -d -m 0700 -o tutor-analyzer -g tutor-analyzer /var/lib/tutor-analyzer/.codex
runuser -u tutor-analyzer -- env HOME=/var/lib/tutor-analyzer CODEX_HOME=/var/lib/tutor-analyzer/.codex codex login --device-auth
```

The account owner completes this login in their browser. Never commit or share
`auth.json`, `.env`, or OAuth tokens. The worker's authentication directory is
mounted only into the worker, not into the web backend.

Configure `.env`:

- Leave `OPENAI_API_KEY` unset.
- Set `AUTO_PROCESS_ZOOM_WEBHOOK_LESSONS=false`; the HTTP handler then accepts
  events without waiting for model inference.
- Set `ANALYZER_UID` and `ANALYZER_GID` to the output of `id -u tutor-analyzer`
  and `id -g tutor-analyzer`.
- Keep the existing Telegram and Zoom settings, including allowed teacher IDs.

Start the single worker:

```bash
docker compose -f docker-compose.yml -f docker-compose.subscription.yml config -q
docker compose -f docker-compose.yml -f docker-compose.subscription.yml up -d worker
```

Run only one subscription worker for this pilot. PostgreSQL holds pending lessons
and their processing status. The worker waits for delayed transcripts, refreshes
the corresponding teacher's expired Zoom access token, and retries transient
processing failures up to five times. Stale processing jobs are recovered after
20 minutes. Failure while delivering the report reuses saved analysis on retry
instead of spending model usage again. A crash during Telegram delivery can still
produce duplicate messages; delivery is not exactly-once.

The CLI receives only the transcript prompt and runs in a temporary directory
with a read-only sandbox, normal approval rules and integrations disabled. It
uses the dedicated analyzer's Codex configuration and an environment without
Telegram, Zoom or API secrets. Keep external MCP servers and user hooks out
of the analyzer profile. Results are validated against the lesson JSON schema. The original source text
is cleared after the report is delivered. Each teacher receives their own report;
the configured admin receives a copy, except when teacher and admin are the same.

## End-to-end test

1. Allow the teacher's numeric Telegram ID.
2. The teacher sends `/start`, then `/connect_zoom`, and connects their own Zoom.
3. The teacher sends `/add_zoom_meeting <meeting-link>`.
4. Verify the production Zoom webhook URL and save its subscription.
5. Hold a short meeting with cloud recording and audio transcription enabled.
6. Wait for Zoom to finish processing, then check `/status` and `/last_report`.

Cloud recording requires an appropriately licensed Zoom host. A Basic account
cannot exercise this cloud-recording pipeline. Flashcard study interactions are
not implemented by this worker; it generates vocabulary and homework in reports.

## Validation

```bash
python -m pytest tests -q
ruff check subscription_worker.py tests/test_subscription_worker.py
```

The private pilot passed all 41 tests and a live structured-output smoke test
through ChatGPT sign-in using an invented short lesson. A real Zoom recording
still needs to be tested before using this setup for real lessons or adding more
teachers. External backups and broader load testing are also required before
expanding the pilot.
