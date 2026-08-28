# Sessions Marketplace

A compact marketplace where **Users** browse and book sessions and **Creators** publish and manage them, built around one hard requirement: booking a session must be correct under concurrency — a session can never be oversold, no matter how many people click "book" at the same instant.

- `DECISIONS.md` — non-trivial engineering decisions and trade-offs, including the full invariants-by-layer breakdown the assignment asks for.
- `DEBUGGING.md` — three real issues hit while building this, with symptom → diagnosis → root cause → fix → verification.
- `PROMPT_LOG.md` — how AI was used, what was rejected/corrected, and where it went wrong.

---

## Quick start

```bash
cp .env.example .env          # fill in OAuth client id/secret if you want real sign-in
docker compose up --build
```

Then open **http://localhost:8080**.

That's the one command. Compose brings up four containers:

| Service | What it is |
|---|---|
| `db` | Postgres 16, data in a named volume (`postgres_data`) |
| `backend` | Django + DRF, migrated and served by gunicorn |
| `frontend` | The React SPA, built and served as static files by its own Nginx |
| `nginx` | The single external entrypoint (port `8080`) — reverse-proxies `/api/`, `/admin/`, `/static/` to `backend`, everything else to `frontend` |

> **Note on this submission:** the Docker Compose setup was authored and statically validated (YAML parses, both Nginx configs pass `nginx -t` syntax checks, `entrypoint.sh` passes a shell syntax check) but Docker itself was not available in the sandbox this was built in, so `docker compose up --build` was not run end-to-end before submission. Every piece it depends on — migrations, the full test suite, and the concurrency reproduction script — **was** run and verified directly against a real local Postgres instance and a real gunicorn process (see `DEBUGGING.md` Issue 3). If `docker compose up --build` surfaces anything, it's most likely an environment-path detail (a missing env var, a container networking name), not the application logic itself. This is disclosed here rather than glossed over, per the assignment's instruction not to hide AI-assisted gaps.

### OAuth setup (optional but needed for real sign-in)

1. Create an OAuth client at [Google Cloud Console](https://console.cloud.google.com/apis/credentials) and/or [GitHub Developer Settings](https://github.com/settings/developers).
2. Set the redirect URI on the provider to exactly `http://localhost:8080/auth/google/callback` (or `.../auth/github/callback`).
3. Put the client id/secret in `.env` (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, etc.) — the redirect URIs in `.env.example` already match step 2.
4. Rebuild: `docker compose up --build` (the frontend bakes `VITE_*` vars in at build time, so a plain restart isn't enough after changing OAuth client IDs).

Without real OAuth credentials, the UI still runs, but sign-in will fail at the provider's consent screen — the dev-only seed endpoint (`/api/_dev/seed-race-demo/`, active only when `DJANGO_DEBUG=true`) and the automated test suite don't need real OAuth at all, since they create users and JWTs directly.

---

## Architecture summary

```
Browser ──▶ nginx (8080) ──▶ /api/*, /admin/, /static/  ──▶ backend (gunicorn, Django+DRF) ──▶ Postgres
                          └──▶ everything else            ──▶ frontend (nginx serving built SPA)
```

**Backend** (`backend/`): three Django apps.
- `accounts` — custom `User` (role: User/Creator, OAuth identity fields), hand-rolled Google/GitHub OAuth code exchange (`oauth.py`), JWT issuance (djangorestframework-simplejwt), a shared DRF exception handler that gives every error a consistent `{"error": {"code", "detail", "status"}}` shape, and `IsCreator`/`IsSessionOwner` permission classes.
- `sessions_app` — the `Session` model and its viewset: public read, creator-gated writes, object-level ownership check.
- `bookings` — the `Booking` model and, in `services.py`, the concurrency-safe `create_booking()` function that is the technical core of this project (see `DECISIONS.md` #1 for why `select_for_update()` was chosen).

**Frontend** (`frontend/`): React + Vite + react-router, no state library beyond React context (`AuthContext`) since the app's state is small. `src/api/client.js` handles JWT attach + silent refresh-on-401. Pages: Login, OAuth callback (handles both provider-cancellation and backend-rejection gracefully), Catalog, Session detail + booking, Creator dashboard (create/edit/delete + booking counts), My bookings, Profile.

**Data persistence:** `db`'s data lives in the named volume `postgres_data`, which is only removed by an explicit `docker compose down -v`. Restarting, rebuilding, or recreating the `backend` or `db` container (`docker compose up --build`, `docker compose restart`) does not touch it.

---

## Running tests / the concurrency proof without Docker

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
# point at a local Postgres, e.g. via the same vars as .env.example
python manage.py migrate
python manage.py test          # 11 tests: authorization + booking rules + concurrency
```

The concurrency test that matters most: `bookings/tests/test_concurrency.py`. It fires 10 threads at a 1-seat session simultaneously (synchronized with a `threading.Barrier` so they hit `create_booking()` as close to simultaneously as possible) and asserts exactly 1 succeeds and 9 get a clean `409`. A second test repeats this for a 3-seat session with 10 racers.

There's also a standalone script that proves the same thing over real HTTP, against a running server, independent of Django's test client:
```bash
python manage.py runserver   # or, better, gunicorn as in entrypoint.sh — see DEBUGGING.md Issue 3
python scripts/race_condition_repro.py --base-url http://localhost:8000 --racers 30 --capacity 1
```
It seeds a session and a pool of racer JWTs via a `DEBUG`-only endpoint, fires all racers' booking requests at once, and exits non-zero if the number of successes doesn't exactly equal capacity.

---

## Known limitations

- **Docker Compose was not run end-to-end** in the environment this was built in (no Docker available) — see the note under Quick Start.
- **No email/password fallback.** OAuth-only by design (per the brief); there's no account-recovery path if someone loses access to their Google/GitHub account.
- **No pagination on the creator dashboard's own-sessions table** beyond DRF's default page size (20) — fine for a single creator's typical catalog, would need an actual paginated table UI at real scale.
- **No rate limiting** on the OAuth callback or booking endpoints. A booking storm is handled *correctly* (no overselling) but not *cheaply* — many rejected 409s under extreme load would still cost a DB round trip and a lock wait each.
- **Refresh tokens aren't blacklisted on logout** (`BLACKLIST_AFTER_ROTATION = False`) — logout only clears the frontend's local copy. A stolen refresh token remains valid until it expires (7 days) rather than being immediately revocable.
- **No frontend test suite** — the 11 automated tests are all backend (authorization + booking rules + concurrency), matching where the assignment weights correctness. Frontend behavior (OAuth callback error states, booking button states) was manually verified via `npm run dev`, not automated.

## What I'd improve with another day

1. Actually run `docker compose up --build` on a machine with Docker and fix whatever the inevitable first-run environment issue turns out to be.
2. Add a Playwright/Cypress smoke test for the two flows that matter most end-to-end: OAuth login → book a session, and creator create → user books → creator sees the count update.
3. Rate-limit `/api/bookings/` per-user (e.g. via DRF throttling) so a scripted retry loop against a full session can't be used to hammer the database.
4. Blacklist refresh tokens on logout (`rest_framework_simplejwt.token_blacklist`) for real session revocation.
5. Turn the creator dashboard's session table into a proper paginated component instead of relying on the browser to render whatever DRF's default page returns.
