from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from bookings.models import Booking
from bookings.services import (
    AlreadyBookedError,
    SessionAlreadyStartedError,
    SessionFullError,
    create_booking,
)
from sessions_app.models import Session

User = get_user_model()


class BookingRuleTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(username="creator1", role=User.Role.CREATOR)
        self.user = User.objects.create_user(username="user1", role=User.Role.USER)
        self.future_session = Session.objects.create(
            creator=self.creator,
            title="Future workshop",
            start_time=timezone.now() + timedelta(days=1),
            capacity=2,
        )
        self.past_session = Session.objects.create(
            creator=self.creator,
            title="Already started",
            start_time=timezone.now() - timedelta(hours=1),
            capacity=5,
        )

    def test_cannot_double_book_same_session(self):
        create_booking(user=self.user, session_id=self.future_session.id)
        with self.assertRaises(AlreadyBookedError):
            create_booking(user=self.user, session_id=self.future_session.id)
        self.assertEqual(
            Booking.objects.filter(user=self.user, session=self.future_session, status="active").count(), 1
        )

    def test_cannot_book_session_that_already_started(self):
        with self.assertRaises(SessionAlreadyStartedError):
            create_booking(user=self.user, session_id=self.past_session.id)
        self.assertFalse(Booking.objects.filter(session=self.past_session).exists())

    def test_cannot_exceed_capacity_sequentially(self):
        u2 = User.objects.create_user(username="user2")
        u3 = User.objects.create_user(username="user3")
        create_booking(user=self.user, session_id=self.future_session.id)
        create_booking(user=u2, session_id=self.future_session.id)
        with self.assertRaises(SessionFullError):
            create_booking(user=u3, session_id=self.future_session.id)

    def test_rebooking_after_cancel_is_allowed(self):
        from bookings.services import cancel_booking

        booking = create_booking(user=self.user, session_id=self.future_session.id)
        cancel_booking(user=self.user, booking_id=booking.id)
        # Should not raise: previous booking is cancelled, not active.
        new_booking = create_booking(user=self.user, session_id=self.future_session.id)
        self.assertEqual(new_booking.status, "active")
