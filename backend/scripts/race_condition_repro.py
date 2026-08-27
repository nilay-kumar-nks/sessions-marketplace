#!/usr/bin/env python
"""
Standalone reproduction script for the booking race condition — hits a
REAL RUNNING SERVER over HTTP (not the Django test client), so it proves
the fix works end-to-end through the actual view/serializer/DB stack,
not just inside a Django TestCase transaction.

Usage (with docker compose already running, or `manage.py runserver`):
    python scripts/race_condition_repro.py --base-url http://localhost:8000 --seats 1 --racers 20

It will:
  1. Create a Creator, a User pool, and a session with the given capacity
     directly via the Django ORM (using manage.py shell -c under the hood
     would be slower/fragile, so this script instead calls a small
     seeding endpoint — see bookings/management/commands/seed_race_demo.py
     — you run that first, then this script does the concurrent HTTP part).
  2. Fire `--racers` concurrent POST /api/bookings/ requests for the same
     session using a thread pool, all released at once via a Barrier.
  3. Print how many succeeded (201) vs were rejected (409), and assert
     successes == capacity.

This is intentionally separate from the seeding step so the HTTP requests
are the only thing measured under concurrency.
"""
import argparse
import json
import sys
import threading
import time
import urllib.request
import urllib.error


def http_post(url, data=None, token=None):
    body = json.dumps(data).encode() if data is not None else b""
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--racers", type=int, default=20)
    parser.add_argument("--capacity", type=int, default=1)
    args = parser.parse_args()

    seed_url = f"{args.base_url}/api/_dev/seed-race-demo/"
    status, payload = http_post(seed_url, {"racer_count": args.racers, "capacity": args.capacity})
    if status != 201:
        print(f"Seeding failed ({status}): {payload}", file=sys.stderr)
        print("Is the server running with DJANGO_DEBUG=true? The seed endpoint is dev-only.", file=sys.stderr)
        sys.exit(1)

    session_id = payload["session_id"]
    capacity = payload["capacity"]
    tokens = payload["racer_tokens"]
    print(f"Seeded session {session_id} with capacity={capacity} and {len(tokens)} racers.")

    results = {"success": 0, "conflict": 0, "other": 0}
    lock = threading.Lock()
    barrier = threading.Barrier(len(tokens))

    def race(token):
        try:
            barrier.wait(timeout=10)
        except threading.BrokenBarrierError:
            pass
        try:
            status, _ = http_post(f"{args.base_url}/api/bookings/", {"session": session_id}, token=token)
        except (urllib.error.URLError, ConnectionResetError, ConnectionRefusedError) as exc:
            # Django's dev server (manage.py runserver) is single-process
            # and can drop a connection under a sudden burst of concurrent
            # requests — that's a dev-server transport hiccup, not a
            # booking-logic failure. Docker Compose runs gunicorn with
            # multiple workers, which does not exhibit this. We still
            # count it explicitly rather than silently losing the sample.
            with lock:
                results["other"] += 1
            print(f"  (transport error, not a booking-logic failure: {exc})")
            return
        with lock:
            if status == 201:
                results["success"] += 1
            elif status == 409:
                results["conflict"] += 1
            else:
                results["other"] += 1

    threads = [threading.Thread(target=race, args=(t,)) for t in tokens]
    start = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)
    elapsed = time.time() - start

    print(f"\nFinished {len(tokens)} concurrent booking attempts in {elapsed:.2f}s")
    print(f"  201 Created (won a seat):        {results['success']}")
    print(f"  409 Conflict (session full):      {results['conflict']}")
    print(f"  Other status codes:               {results['other']}")

    if results["success"] == capacity and results["other"] == 0:
        print(f"\nPASS: exactly {capacity} booking(s) succeeded, matching capacity.")
        sys.exit(0)
    else:
        print(f"\nFAIL: expected exactly {capacity} successes, got {results['success']}.")
        sys.exit(1)


if __name__ == "__main__":
    main()
