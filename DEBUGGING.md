# DEBUGGING.md

Real issues hit while building this (not retrofitted after the fact — these happened during the actual `makemigrations`/`test`/script runs recorded in this repo's commit history and in PROMPT_LOG.md).

---

## Issue 1: `makemigrations` crashed at import time with `AssertionError` on `PrimaryKeyRelatedField`

**Symptom.**
```
python manage.py makemigrations
...
AssertionError: PrimaryKeyRelatedField(read_only=True) should not also have
`queryset` argument, or set `read_only=False`.
```
Django wouldn't even get to generating migrations — the crash happened during app loading, before any model/migration code ran.

**Diagnosis.** The traceback pointed at `bookings/serializers.py`. The `BookingCreateSerializer` was written as:
```python
class BookingCreateSerializer(serializers.Serializer):
    session = serializers.PrimaryKeyRelatedField(queryset=None)

    def __init__(self, *args, **kwargs):
        from sessions_app.models import Session
        super().__init__(*args, **kwargs)
        self.fields["session"].queryset = Session.objects.all()
```
The intent was to avoid a circular import (`bookings` importing `sessions_app.models` at module load time, while `sessions_app` doesn't import `bookings` — so actually no cycle existed, but the pattern was copied defensively from a case where one might). The field is declared as a **class attribute**, which DRF evaluates and validates *immediately* at class-definition time — `queryset=None` on a writable field fails DRF's internal assertion before `__init__` ever gets a chance to patch it in.

**Root cause.** Class-body field declarations in DRF serializers are evaluated once, at class creation, not per-instance. Setting `queryset=None` there is invalid the moment the class body runs — the `__init__` override patching `.queryset` afterward is too late; the assertion already fired during `class BookingCreateSerializer(...)` execution itself.

**Fix.** Moved the field construction into `get_fields()`, which DRF calls per-instance (lazily), so the `Session` queryset is built fresh each time a serializer instance is created and the field is never in the invalid `queryset=None` state:
```python
class BookingCreateSerializer(serializers.Serializer):
    def get_fields(self):
        from sessions_app.models import Session
        return {"session": serializers.PrimaryKeyRelatedField(queryset=Session.objects.all())}
```

**Verification.** Re-ran `python manage.py makemigrations` — it completed cleanly and generated the three expected initial migrations (`accounts`, `sessions_app`, `bookings`). Also covered indirectly by every booking test in `bookings/tests/`, since all of them go through `BookingCreateSerializer` via the API client (`APITestCase`).

---

## Issue 2: Authorization test failed on the wrong expected error code (`PermissionDenied` vs `permission_denied`)

**Symptom.**
```
FAIL: test_plain_user_cannot_create_session
AssertionError: 'permission_denied' != 'PermissionDenied'
```

**Diagnosis.** The test asserted `resp.data["error"]["code"] == "PermissionDenied"`, assuming DRF's exception class name (`PermissionDenied`) would flow through unchanged into the custom exception handler's `code` field. Printing the actual response during the failing test run showed DRF's `PermissionDenied` exception carries a `default_code` attribute of `"permission_denied"` (snake_case, DRF's convention for machine-readable error codes) — the class *name* and its `default_code` are different strings, and `accounts/exceptions.py::custom_exception_handler` correctly reads `default_code`, not the class name.

**Root cause.** Wrong assumption in the test about DRF's internal error-code convention, written before actually inspecting a live error response. The application code (`custom_exception_handler`) was right the whole time; the test's expectation was wrong.

**Fix.** Corrected the test assertion to match DRF's actual convention:
```python
self.assertEqual(resp.data["error"]["code"], "permission_denied")
```
No production code changed — this confirms the exception handler was already doing the right thing, and the test now actually documents the real contract the frontend can rely on (`error.code === "permission_denied"` for role-based rejections).

**Verification.** Full test suite (`python manage.py test`) passes, 11/11, including this one.

---

## Issue 3: Concurrent booking script showed dropped connections under `manage.py runserver`, not under gunicorn

**Symptom.** Running `scripts/race_condition_repro.py --racers 30` against a plain `python manage.py runserver` instance produced:
```
201 Created (won a seat):        1
409 Conflict (session full):      24
Other status codes:               5   <- ConnectionResetError, not 4xx/5xx
```
The *business logic* result was still correct (exactly 1 winner), but 5 of 30 requests never got a real HTTP response at all — they errored at the socket level.

**Diagnosis.** This looked at first like it might be a bug in the locking logic dropping requests under load. Ran the same 30-racer script again immediately after switching the server process to `gunicorn config.wsgi:application --workers 4 --threads 2` (same code, same database, only the WSGI server changed):
```
201 Created (won a seat):        1
409 Conflict (session full):      29
Other status codes:               0
```
Zero drops. Re-ran at higher concurrency (40 racers, capacity 5) — still zero drops, exactly 5 winners.

**Root cause.** `manage.py runserver` is Django's single-process development server; it is explicitly documented as unfit for handling real concurrent load and has a small connection backlog. It was never a bug in `create_booking()` — it was the wrong server for a concurrency test. The application-level correctness (never more winners than capacity) held in *both* cases; only the transport layer behaved differently.

**Fix.** No application code changed. Documented this in the script itself (`scripts/race_condition_repro.py`, the `race()` function's exception handler) so future runs don't misdiagnose a transport-level connection reset as a booking-logic failure, and confirmed `docker-compose`'s backend service runs gunicorn with multiple workers (`backend/entrypoint.sh`), not `runserver`, so this class of drop should not occur in the dockerized deployment either.

**Verification.** `scripts/race_condition_repro.py --racers 40 --capacity 5` against gunicorn: exactly 5 successes, 35 conflicts, 0 transport errors, script exits 0 (PASS).

---

## Issue 4: Backend Dockerfile's non-root user would fail `collectstatic` against the named volume

**Symptom.** Not caught by running anything (Docker wasn't available to actually run this Dockerfile) — caught by re-reading `backend/Dockerfile` and `docker-compose.yml` side by side while writing the final documentation pass. The Dockerfile did:
```dockerfile
COPY . .
RUN adduser --disabled-password --no-create-home appuser && chown -R appuser /app
USER appuser
...
ENTRYPOINT ["./entrypoint.sh"]   # runs `python manage.py collectstatic` as appuser
```
and `docker-compose.yml` mounts `static_files:/app/staticfiles` — a **named volume** — into that same backend service.

**Diagnosis.** Named volumes are created by the Docker daemon at container *start*, not at image *build* time, and a freshly created named volume is owned by root regardless of what the image's `chown` did to that path during the build. So the build-time `chown -R appuser /app` is silently irrelevant to `/app/staticfiles` specifically, once the volume mounts over it — `appuser` would hit a permission-denied error the first time `collectstatic` tried to write there. This class of bug is easy to miss because `docker build` succeeds cleanly (the chown runs fine against the image's own filesystem); it only surfaces at `docker run`/`docker compose up` time, against the real volume — which could not be executed in this sandbox to confirm directly.

**Root cause.** Build-time filesystem permissions and runtime volume-mount ownership are two different things, and a `chown` in a `Dockerfile` has no effect on a path that gets a volume mounted over it later.

**Fix.** Removed the `appuser`/`USER` drop-privilege step; the container now runs as root. Documented the trade-off explicitly in both `backend/Dockerfile` (inline comment) and `DECISIONS.md` #5, including what a proper fix would look like (init container or entrypoint-level `chown` before dropping privileges) for a real deployment.

**Verification.** Could not verify end-to-end against a real named volume without Docker. Verified the reasoning against Docker's documented behavior for named volumes and confirmed the fix removes the specific `USER appuser` line that would have caused it — this is flagged in the README as something to double check is actually fixed on a machine with Docker installed, rather than claimed as fully verified.
