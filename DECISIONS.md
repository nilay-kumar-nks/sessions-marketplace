# DECISIONS.md

Non-trivial decisions made while building this, beyond what the brief forced directly.

---

## 1. Pessimistic row locking (`select_for_update`) vs. optimistic concurrency for booking capacity

**The problem.** Two users can hit "book" on the last seat within milliseconds of each other. A naive `count active bookings; if count < capacity: create()` has a window between the read and the write where both requests can pass the check.

**Options considered.**
- **Optimistic concurrency**: add a `version` column on `Session`, do the count-and-insert, and retry on a version conflict (or use `UPDATE ... WHERE version = X` to detect the race after the fact).
- **Pessimistic locking**: wrap the booking attempt in a transaction that takes a row lock on the `Session` (`SELECT ... FOR UPDATE`) before counting, so a second concurrent transaction physically blocks until the first commits.
- **Database-level atomic counter**: keep a `seats_remaining` integer on `Session` and do `UPDATE sessions SET seats_remaining = seats_remaining - 1 WHERE id = %s AND seats_remaining > 0`, checking `rowcount`.

**Choice made.** Pessimistic locking via `select_for_update()` inside `transaction.atomic()` (see `bookings/services.py`).

**Trade-off.** The atomic-counter approach is arguably the single fastest option under very high contention (no lock wait, just a conditional UPDATE), but it makes the "how many confirmed bookings does this session have" fact live in two places (the counter and the actual `Booking` rows), which invites drift if a booking is ever cancelled, refunded, or modified outside that one code path. Optimistic concurrency avoids blocking threads but means a loser gets an ambiguous "please retry" instead of a clear answer, and under intense contention for one popular session it retries many times before failing, wasting more work than a lock wait would. `select_for_update()` was chosen because: (a) it's easy to reason about — the code that decides "is there a free seat" and the code that inserts the booking are in the same transaction, guarded by the same lock — and (b) losing this specific race is a legitimate final answer ("you didn't get the seat"), not a transient conflict worth retrying, so blocking-then-failing-cleanly is the right UX, not blocking-then-retrying. The cost is that a lock is held for the duration of one small transaction per session, which only serializes bookings for *that* session — different sessions book fully in parallel, so this doesn't become a global bottleneck under the marketplace's actual traffic pattern (many distinct sessions, not one session id).

---

## 2. Hand-rolled OAuth exchange vs. a batteries-included library (django-allauth / python-social-auth)

**The problem.** The brief requires Google or GitHub OAuth with the backend issuing JWTs, but doesn't mandate a specific implementation approach.

**Options considered.**
- `django-allauth`: handles both providers, session cookies, and a lot of edge cases out of the box, but is built around Django's session-based auth and account-linking UI, which then has to be bent to also emit JWTs for an SPA — most of its surface area (email verification flows, social account management pages) is unused here.
- `python-social-auth` / `social-auth-app-django`: similar shape, similar mismatch with a pure-API + SPA architecture.
- A small hand-written `oauth.py` (three HTTP calls per provider: exchange code → fetch profile → normalize) feeding a plain `get-or-create local User` + issue JWT view.

**Choice made.** Hand-rolled exchange (`accounts/oauth.py`, `accounts/views.py::OAuthCallbackView`).

**Trade-off.** The library approach is the safer choice for a production system that will add more providers or more identity edge cases over time — it's battle-tested against token refresh quirks, provider API changes, and security footguns that a 100-line module doesn't anticipate. For this assignment, though, the reviewer needs to see and evaluate exactly how OAuth code becomes a local `User` and a JWT, and a library would hide that behind configuration. The explicit version is also easier to unit test and to explain in this file. The real cost: if a third provider were added, some of this (state/CSRF token handling on the frontend redirect, provider-specific quirks like GitHub's separate `/user/emails` call for private emails) would need to be written again rather than configured.

---

## 3. Where the "prevent booking after session start" check lives

**The problem.** The brief requires rejecting bookings for sessions that have already started. This could be enforced at multiple layers.

**Options considered.**
- **Database constraint**: a `CHECK` constraint comparing `start_time` to `now()` doesn't work in Postgres — `now()` is not immutable at constraint-definition time in the way `CHECK` requires for this kind of temporal comparison, and constraints can't reference the current time as a moving target.
- **Serializer/form validation only**: check `start_time` against `timezone.now()` in a DRF serializer's `validate()`.
- **Service-layer check inside the same transaction as the capacity check.**

**Choice made.** Service-layer check, first thing inside `create_booking()`'s transaction, before the capacity/duplicate checks (see `bookings/services.py`).

**Trade-off.** A serializer-level check would run *before* the transaction/lock is even acquired, which is fine for this particular rule (a session's `start_time` doesn't change while a booking request is in flight, so there's no race to protect here) — but putting it in the serializer instead of the service would mean the rule only applies to requests that go through that specific DRF view, and a second entry point into booking creation (a management command, a batch import, a future internal API) could silently skip it. Putting it in the service function makes it apply to every caller of `create_booking()`, at the cost of the check running slightly later than it strictly needs to (inside the transaction rather than before it) — a negligible cost since it's a single indexed-column comparison, not a query needing the lock.

---

## 4. One partial-unique DB constraint *and* an application-level `.exists()` check for double-booking — not just one

**The problem.** "Prevent the same user from actively booking the same session twice" could be enforced in the database, in application logic, or both. Doing it in only one place is simpler.

**Options considered.**
- **DB constraint only**: rely on `UniqueConstraint(fields=["user","session"], condition=Q(status="active"))` and catch `IntegrityError` in the view, converting it to a 409.
- **Application check only**: `Booking.objects.filter(user=..., session=..., status="active").exists()` before inserting, no DB constraint.
- **Both**, with the application check as the primary path (returns a clean domain error most of the time) and the DB constraint as a safety net whose `IntegrityError` is caught and converted to the same error type.

**Choice made.** Both (see `bookings/services.py::create_booking`).

**Trade-off.** Belt-and-suspenders costs a small amount of redundant code (the `except IntegrityError` branch will, in the current single-process-per-request-with-a-lock design, essentially never fire, since the `select_for_update()` on the session already serializes concurrent attempts for the same session before the `.exists()` check runs). The reason to keep it anyway: the DB constraint is what actually prevents duplicate active bookings if this invariant is ever exercised from a path this review didn't anticipate — a Django admin bulk action, a future async worker, a direct SQL migration script — none of which would go through `create_booking()`'s lock. The application check exists purely for the better error message and status code; the constraint exists as the actual source of truth. This is explicitly the "which invariants are protected in the database vs. application logic" split the brief asks about — full answer in the section below.

---

## Invariant enforcement: database vs. application logic vs. frontend

The assignment asks explicitly which invariants are protected where, and why a frontend `remainingSeats` check is insufficient. This section is that answer.

| Invariant | Protected in DB | Protected in application logic | Notes |
|---|---|---|---|
| A session can never have more active bookings than its capacity | Indirectly — no DB constraint can express "COUNT(rows matching X) <= session.capacity" as a `CHECK` or `UNIQUE` constraint, since it's an aggregate across a related table, not a property of a single row | **Yes — this is the primary defense.** `select_for_update()` on the `Session` row inside `transaction.atomic()` serializes the read-count-then-insert sequence per session (`bookings/services.py::create_booking`) | This is the invariant the assignment's engineering challenge is about. It **must** live in application logic here because Postgres constraints can't express cross-row aggregate conditions declaratively; the closest DB-native tool would be a `SERIALIZABLE` isolation level with retry-on-conflict, which trades a lock wait for a retry loop and doesn't remove the need for application code to react to the conflict anyway |
| A user cannot have two *active* bookings for the same session | **Yes — this is the primary defense.** `UniqueConstraint(fields=["user","session"], condition=Q(status="active"))` on `Booking` | Yes, as a secondary/faster-feedback check (`.exists()` before insert) | Unlike capacity, this invariant *is* expressible as a single-table constraint, so the DB is the source of truth and the application check is purely for a friendlier error message before hitting the DB |
| A session cannot be booked after it has started | No (see Decision 3 — not expressible as a stable `CHECK` constraint against a moving "now") | **Yes — sole defense.** Checked first in `create_booking()` against `timezone.now()` | Low risk of a race since `start_time` is static for the duration of a request |
| A non-creator cannot create/edit/delete sessions | No — roles are apply logic, not a DB-level access rule (this app doesn't use Postgres row-level security) | **Yes — sole defense.** DRF permission classes (`IsCreator`, `IsSessionOwner`) gate the view before any DB write is attempted | Enforced server-side regardless of what the frontend UI does or does not render |

**Why a frontend `remainingSeats` check is insufficient**, concretely:

1. **It's stale by construction.** The number the browser has was correct at the moment the page loaded (or was last refreshed). Any booking by any other user between that moment and the click invalidates it. There is no way to make a value fetched over HTTP "live" without re-fetching immediately before every booking attempt — and even then, a second request could land in the gap between that re-fetch and the booking POST.
2. **It's not enforceable.** A frontend check is a `disabled` attribute on a button and an `if` statement in JavaScript. Nothing stops a client from calling `POST /api/bookings/` directly (curl, Postman, a modified build of the SPA, a competing frontend) with a stale or fabricated belief about remaining seats. The frontend's job here is UX (don't let someone click a dead button; show them why), not correctness.
3. **Even a "check right before submit" frontend call is a TOCTOU bug, not a fix.** "Check remaining seats, then submit" from the browser is the exact same race condition the backend has to close, just moved to a slower, less controllable location (across a network round-trip to the user's browser instead of inside one DB transaction). Whichever layer does the check-then-act needs it to be atomic with the write; only the backend, next to the database, can make that atomic.

The frontend in this project (`SessionDetail.jsx`) does display `remaining_seats` from the API and disables the button when it's `0` — but that is explicitly a UX hint, not the enforcement mechanism, and the code comment there says so. Every booking attempt still goes to the backend and the backend's transactional response (200/201 vs. 409) is the only thing the UI trusts as the actual outcome.

---

## 5. Running the backend container as root instead of a dropped-privilege `appuser`

**Ambiguity/problem.** Container security best practice is "don't run as root." An earlier version of `backend/Dockerfile` did exactly that: created an `appuser`, `chown -R`'d `/app` to it at build time, and switched to it with `USER appuser` before the entrypoint ran `collectstatic`, which writes into `/app/staticfiles`.

**Options considered.**
- **Keep the non-root `appuser`** and separately fix the volume ownership (e.g. an init container or a `chown` step that runs as root before dropping privileges in the entrypoint itself, using something like `gosu`/`su-exec`).
- **Drop the non-root user entirely** and run the container as root.

**Choice made.** Run as root for this assignment (see the comment left in `backend/Dockerfile` explaining why).

**Trade-off.** The reason this matters at all: `/app/staticfiles` in `docker-compose.yml` is a *named volume* (`static_files:/app/staticfiles`), not a path baked into the image. Docker creates named volumes fresh, owned by root, at container start — **after** the image's build-time `chown -R appuser /app` already ran. So the chown is silently overridden by the volume mount, and `appuser` gets a permission-denied error the first time `collectstatic` tries to write into that directory — a failure that only appears at container *runtime* against the real volume, not during `docker build`, which is exactly the kind of thing that ships unnoticed. Running as root sidesteps the mismatch entirely and keeps the entrypoint script simple, at the cost of not following container-hardening best practice. For a real production deployment this should be revisited with a proper fix (init container to `chown` the volume once, or a fixed UID shared between image and volume) rather than left as root indefinitely — flagged here and in the README's "what I'd improve" section rather than silently accepted.


