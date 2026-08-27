"""
Reproduces the race condition described in the assignment: N users hit
"book" on a 1-seat session at (nearly) the same instant. Asserts that the
number of ACTIVE bookings never exceeds capacity, regardless of how many
threads raced for the seat.

Uses TransactionTestCase (not TestCase) because TestCase wraps the whole
test in one outer transaction and rolls it back at the end, which would
hide real cross-connection locking behavior. TransactionTestCase commits
for real against Postgres and truncates tables afterwards, which is what
we need to actually exercise `select_for_update()` across concurrent
connections.
"""
import threading
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from accounts.exceptions import AppError
from bookings.models import Booking
from bookings.services import create_booking
from sessions_app.models import Session

User = get_user_model()


class BookingConcurrencyTest(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.creator = User.objects.create_user(username="creator1", role=User.Role.CREATOR)
        self.session = Session.objects.create(
            creator=self.creator,
            title="1-seat workshop",
            start_time=timezone.now() + timedelta(days=1),
            capacity=1,
        )
        self.users = [
            User.objects.create_user(username=f"racer{i}") for i in range(10)
        ]

    def test_only_one_booking_wins_the_last_seat(self):
        results = {"success": 0, "failure": 0}
        lock = threading.Lock()
        barrier = threading.Barrier(len(self.users))

        def attempt_booking(user):
            try:
                # All threads wait here so they hit create_booking as close
                # to simultaneously as possible, maximizing the chance of
                # exposing the race if the locking were missing/wrong.
                barrier.wait(timeout=5)
                create_booking(user=user, session_id=self.session.id)
                with lock:
                    results["success"] += 1
            except AppError:
                with lock:
                    results["failure"] += 1
            finally:
                # Each thread gets its own DB connection; close it so we
                # don't leak connections across the 10 threads in this test.
                connection.close()

        threads = [threading.Thread(target=attempt_booking, args=(u,)) for u in self.users]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        active_count = Booking.objects.filter(session=self.session, status=Booking.Status.ACTIVE).count()

        self.assertEqual(active_count, 1, "Session capacity of 1 must never be exceeded")
        self.assertEqual(results["success"], 1, "Exactly one of the 10 concurrent racers should win the seat")
        self.assertEqual(results["failure"], 9, "The other nine should be rejected with SessionFullError")

    def test_capacity_three_lets_exactly_three_through(self):
        self.session.capacity = 3
        self.session.save(update_fields=["capacity"])

        results = {"success": 0, "failure": 0}
        lock = threading.Lock()
        barrier = threading.Barrier(len(self.users))

        def attempt_booking(user):
            try:
                barrier.wait(timeout=5)
                create_booking(user=user, session_id=self.session.id)
                with lock:
                    results["success"] += 1
            except AppError:
                with lock:
                    results["failure"] += 1
            finally:
                connection.close()

        threads = [threading.Thread(target=attempt_booking, args=(u,)) for u in self.users]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        active_count = Booking.objects.filter(session=self.session, status=Booking.Status.ACTIVE).count()
        self.assertEqual(active_count, 3)
        self.assertEqual(results["success"], 3)
        self.assertEqual(results["failure"], 7)
