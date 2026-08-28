# PROMPT_LOG.md

Tool used: **Claude (Sonnet 5)**, via the Claude.ai chat interface with its coding/computer-use tools (bash, file read/write, direct execution of `manage.py`, `npm`, and `nginx -t` inside a Linux sandbox). This was not a code-suggestion tool like Copilot — the assistant had a real shell and wrote/ran/tested the code directly, which is reflected below.

This log covers the material prompts across the build. Trivial follow-ups ("continue") that just resumed an already-agreed plan are not logged separately from the phase they belong to.

---

### Prompt 1
> [Pasted the full assignment brief] "I've read through the assignment... What would be most useful right now?" → user selected **"Build the whole project end-to-end with me"**

**What I used:** Claude's proposed scope — Django+DRF backend, React frontend, Postgres, `select_for_update()`-based booking concurrency control, Docker Compose with a dedicated Nginx reverse-proxy container, and the four required docs.

**What I changed/rejected:** Nothing yet at this stage — this was a planning prompt.

**How I verified:** N/A (planning only).

---

### Prompt 2 (implicit, via tool use)
Claude generated the entire backend (`accounts`, `sessions_app`, `bookings` Django apps), including the custom `User` model, hand-rolled OAuth exchange (`accounts/oauth.py`), the `select_for_update()`-based `create_booking()` service, DRF permission classes, and a full test suite (authorization tests + a genuine multi-threaded concurrency test using `TransactionTestCase` + `threading.Barrier`).

**What I used:** All of it, after review — this is the technical core of the assignment and matches the concurrency-safety approach documented in `DECISIONS.md` #1.

**What I changed/rejected:**
- Rejected the first draft of `BookingCreateSerializer` (declared `PrimaryKeyRelatedField(queryset=None)` as a class attribute) — it crashed `makemigrations` outright. See `DEBUGGING.md` Issue 1. Had Claude fix it by moving field construction into `get_fields()`.
- Rejected an assumption baked into the first authorization test (`resp.data["error"]["code"] == "PermissionDenied"`) — the actual DRF convention is snake_case (`permission_denied`). See `DEBUGGING.md` Issue 2. Corrected the test rather than the (already-correct) application code.
- Asked Claude to actually **run** `makemigrations`, `migrate`, and the full test suite against a real local Postgres instance rather than just asserting the code "should work" — this is what surfaced both issues above in the first place.

**How I verified:** Ran `python manage.py test` and reviewed the actual output — 11/11 tests green against real Postgres. Also had Claude write and run a standalone HTTP-level reproduction script (`scripts/race_condition_repro.py`) against a running server, independent of the Django test client, specifically because a `TestCase`/`TransactionTestCase` result alone wouldn't confirm the fix works through the real view/serializer/gunicorn stack, not just inside Python.

---

### Prompt 3 (implicit, via tool use)
Claude built the React frontend (Vite + react-router), including the JWT-refresh-on-401 API client, OAuth redirect + callback handling (with explicit provider-cancellation and backend-rejection error states), and pages for catalog/detail/booking/creator-dashboard/my-bookings/profile.

**What I used:** All of it. In particular, kept Claude's explicit design choice in `SessionDetail.jsx` to never let the displayed `remaining_seats` gate a booking attempt client-side beyond disabling an already-full button — every booking attempt still round-trips to the backend, which is the actual source of truth (see `DECISIONS.md`, "why a frontend remainingSeats check is insufficient").

**What I changed/rejected:** Had Claude remove a dynamic `import()` inside `CreatorDashboard.jsx` that Vite's build flagged as an ineffective code-split (the module was already statically imported elsewhere, so the dynamic import bought nothing and just added noise to the build output) — switched it to a plain static import.

**How I verified:** Ran `npm run build` and `npm run dev` and checked the actual terminal output (build succeeded with zero warnings after the fix; dev server served real HTML on request) rather than accepting "this should build fine."

---

### Prompt 4 (implicit, via tool use)
Claude built Docker Compose (four services: `db`, `backend`, `frontend`, `nginx`), the backend `Dockerfile`/`entrypoint.sh`, and two separate Nginx configs (one serving the built SPA, one acting as the actual reverse proxy in front of both).

**What I used:** The overall shape — a single external port (8080) fronted by a dedicated reverse-proxy container, matching the brief's explicit requirement for a separate Nginx/reverse-proxy container rather than folding that responsibility into the frontend container.

**What I changed/rejected:** Rejected Claude's first version of the reverse-proxy's `/static/` block, which used `proxy_pass` to the backend container. That's wrong for a production Django deployment (`DEBUG=false` means gunicorn does not serve static files itself) — it would 404 in production even though it might appear to work if tested only with `DEBUG=true`. Had it changed to `alias` against a shared named Docker volume that both the backend's `collectstatic` step and Nginx mount. Also rejected the backend Dockerfile's non-root `appuser` step after a later review found it would fail against that same named volume's actual runtime ownership — see `DEBUGGING.md` Issue 4 and `DECISIONS.md` #5.

**How I verified:** Docker itself is not available in the sandbox this conversation ran in, so a full `docker compose up` could not be executed end-to-end here. Verified what could be checked without Docker: `docker-compose.yml` parses as valid YAML; the frontend's SPA nginx config (`frontend/nginx.spa.conf`) passes `nginx -t` outright; the reverse-proxy config (`nginx/default.conf`) fails `nginx -t` only on DNS resolution of the Docker Compose service names `backend`/`frontend` (expected outside an actual Docker network — confirmed by re-running `nginx -t` against a copy with those hostnames swapped for `127.0.0.1`, which passed), so its syntax itself is sound. The backend's `entrypoint.sh` passes a shell syntax check (`sh -n`). The migrate/collectstatic/gunicorn sequence in it matches what was already proven to work when run manually against a real local Postgres in the earlier backend phase. This is a known gap, flagged in the README as the first thing to run and fix on a machine with Docker installed.

---

## What AI got wrong / what I corrected

1. **`PrimaryKeyRelatedField(queryset=None)` as a class attribute** (`bookings/serializers.py`). Claude's first draft tried to patch `.queryset` onto the field inside `__init__`, not realizing DRF validates the field's arguments at class-definition time, before any instance (and thus any `__init__` call) exists. This crashed `python manage.py makemigrations` immediately. Fixed by moving field construction into `get_fields()`, which is evaluated lazily per-instance. Full detail in `DEBUGGING.md` Issue 1.

2. **Wrong assumption about DRF's error-code casing in a test** (`sessions_app/tests/test_authorization.py`). Claude wrote a test asserting the API's error code would be `"PermissionDenied"` (matching the Python exception class name), when DRF's actual convention — which the application's own exception handler correctly relies on — is the snake_case `default_code` attribute, `"permission_denied"`. This wasn't a bug in the shipped code (the exception handler was right), but it was a wrong claim in the test suite, caught only by actually running the tests and reading the failure rather than trusting that the code "looks right." Full detail in `DEBUGGING.md` Issue 2.

3. **Nginx `/static/` block assumed `DEBUG=true` static serving.** Claude's first cut of the reverse-proxy config proxied `/static/` straight to the Django/gunicorn container, which only serves static files when `DEBUG=true`. Since `docker-compose.yml` deliberately sets `DJANGO_DEBUG=false` for a production-shaped deployment, this would have silently 404'd on admin CSS/JS the first time anyone opened `/admin/` through the compose stack. Caught by inspecting the config against the `DEBUG=false` setting (Docker wasn't available in this sandbox to run it directly) — flagged as the highest-priority thing to double-check on a machine with Docker installed.

4. **Non-root container user vs. named-volume ownership.** Claude's Dockerfile dropped privileges to an `appuser` after `chown -R`'ing `/app` at build time, but `docker-compose.yml` mounts a fresh named volume over `/app/staticfiles` at container start — which Docker always creates owned by root, silently undoing the build-time chown for that specific path. `collectstatic` running as `appuser` would hit a permission error the first time the container actually ran with that volume attached. Caught by re-reading the Dockerfile against the compose file's volume mounts, not by running it (Docker wasn't available). Fixed by dropping the non-root user for now and documenting the trade-off in `DECISIONS.md` #5 and `DEBUGGING.md` Issue 4, rather than silently leaving an unverified privilege-drop in place.
