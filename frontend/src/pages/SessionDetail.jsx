import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { sessions, bookings } from '../api/resources'
import { useAuth } from '../context/AuthContext'

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: 'full', timeStyle: 'short' })
}

export default function SessionDetail() {
  const { id } = useParams()
  const { isAuthenticated } = useAuth()
  const navigate = useNavigate()
  const [session, setSession] = useState(null)
  const [error, setError] = useState(null)
  const [bookingState, setBookingState] = useState('idle') // idle | booking | booked | error

  const load = () => sessions.retrieve(id).then(setSession).catch((e) => setError(e.detail))

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  const handleBook = async () => {
    if (!isAuthenticated) {
      navigate('/login')
      return
    }
    setBookingState('booking')
    setError(null)
    try {
      // We show session.remaining_seats to the user as a hint, but we do
      // NOT trust it client-side: we always submit the booking and let the
      // backend's transactional capacity check be the source of truth.
      // Someone else may have taken the last seat between page load and
      // this click — the backend response is what actually decides it.
      await bookings.create(Number(id))
      setBookingState('booked')
      load() // refresh remaining seat count from the server
    } catch (err) {
      setBookingState('error')
      setError(err.detail)
    }
  }

  if (error && !session) return <p className="error-text">{error}</p>
  if (!session) return <p>Loading…</p>

  return (
    <div className="detail-page">
      <h1>{session.title}</h1>
      <p className="muted">hosted by {session.creator_username}</p>
      <p>{formatDate(session.start_time)} · {session.duration_minutes} min</p>
      <p>{session.location}</p>
      <p>{session.description}</p>
      <p>
        {session.remaining_seats > 0 ? (
          <span className="badge badge-ok">{session.remaining_seats} of {session.capacity} seats left</span>
        ) : (
          <span className="badge badge-full">Fully booked</span>
        )}
      </p>

      {bookingState === 'booked' ? (
        <p className="success-text">You're booked in! See it under "My bookings".</p>
      ) : (
        <button
          className="btn"
          disabled={session.has_started || session.remaining_seats <= 0 || bookingState === 'booking'}
          onClick={handleBook}
        >
          {session.has_started
            ? 'Session already started'
            : session.remaining_seats <= 0
              ? 'Fully booked'
              : bookingState === 'booking'
                ? 'Booking…'
                : 'Book this session'}
        </button>
      )}
      {bookingState === 'error' && <p className="error-text">{error}</p>}
    </div>
  )
}
