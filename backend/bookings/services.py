"""
Booking creation logic, isolated from the view so it can be unit- and
concurrency-tested directly (see bookings/tests/test_concurrency.py).

THE RACE CONDITION AND HOW IT'S CLOSED
---------------------------------------
Naive implementation:
    count = Booking.objects.filter(session=s, status="active").count()
    if count < s.capacity:
        Booking.objects.create(session=s, user=u, status="active")

Two requests for the last seat can both run the COUNT before either INSERT
commits. Both see `count < capacity` and both insert -> oversold session.

Fix: before doing the capacity check, take a row lock on the Session with
`select_for_update()` inside an atomic transaction. Postgres will block a
second concurrent transaction attempting to lock the *same* session row
until the first transaction commits or rolls back. That serializes the
read-count-then-write sequence for a given session, which is exactly the
critical section that needs to be atomic. Bookings for *different*
sessions are unaffected and proceed fully in parallel.

This is deliberately a pessimistic lock (not an optimistic
retry-on-conflict) because losing a race here should mean "you didn't get
the seat", not "please resubmit" — a plain 409 is the correct UX and a
retry loop would only add latency without changing the outcome.
"""
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.exceptions import AppError
from sessions_app.models import Session
from .models import Booking


class SessionFullError(AppError):
    status_code = 409
    code = "session_full"


class AlreadyBookedError(AppError):
    status_code = 409
    code = "already_booked"


class SessionAlreadyStartedError(AppError):
    status_code = 409
    code = "session_already_started"


def create_booking(*, user, session_id: int) -> Booking:
    with transaction.atomic():
        try:
            # Row lock: serializes concurrent bookings for THIS session only.
            session = Session.objects.select_for_update().get(pk=session_id)
        except Session.DoesNotExist:
            raise AppError("Session not found.")

        if session.start_time <= timezone.now():
            raise SessionAlreadyStartedError("This session has already started.")

        if Booking.objects.filter(user=user, session=session, status=Booking.Status.ACTIVE).exists():
            raise AlreadyBookedError("You already have an active booking for this session.")

        confirmed = Booking.objects.select_for_update().filter(
            session=session, status=Booking.Status.ACTIVE
        ).count()
        if confirmed >= session.capacity:
            raise SessionFullError("This session is fully booked.")

        try:
            return Booking.objects.create(user=user, session=session, status=Booking.Status.ACTIVE)
        except IntegrityError:
            # Belt-and-suspenders: the partial unique constraint catches a
            # double-booking-by-same-user attempt even if application logic
            # above were ever bypassed or raced (e.g. two tabs submitting
            # at the exact same instant before the .exists() check above
            # was evaluated by either — the SELECT ... FOR UPDATE above
            # already prevents this in practice, but the DB constraint is
            # the real source of truth, not the Python check).
            raise AlreadyBookedError("You already have an active booking for this session.")


def cancel_booking(*, user, booking_id: int) -> Booking:
    with transaction.atomic():
        try:
            booking = Booking.objects.select_for_update().get(pk=booking_id, user=user)
        except Booking.DoesNotExist:
            raise AppError("Booking not found.")
        if booking.status == Booking.Status.ACTIVE:
            booking.status = Booking.Status.CANCELLED
            booking.cancelled_at = timezone.now()
            booking.save(update_fields=["status", "cancelled_at"])
        return booking
