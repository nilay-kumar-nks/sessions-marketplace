import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { bookings } from '../api/resources'

export default function MyBookings() {
  const [active, setActive] = useState(null)
  const [past, setPast] = useState(null)
  const [error, setError] = useState(null)

  const load = () => {
    bookings.list('active').then((d) => setActive(d.results ?? d)).catch((e) => setError(e.detail))
    bookings.list('past').then((d) => setPast(d.results ?? d)).catch((e) => setError(e.detail))
  }

  useEffect(load, [])

  const cancel = async (id) => {
    await bookings.cancel(id)
    load()
  }

  const renderList = (list, cancellable) => {
    if (!list) return <p>Loading…</p>
    if (list.length === 0) return <p className="muted">Nothing here yet.</p>
    return (
      <ul className="booking-list">
        {list.map((b) => (
          <li key={b.id}>
            <Link to={`/sessions/${b.session}`}>{b.session_detail?.title}</Link>
            <span className="muted"> — {new Date(b.session_detail?.start_time).toLocaleString()}</span>
            {cancellable && b.status === 'active' && (
              <button className="btn btn-small btn-danger" onClick={() => cancel(b.id)}>Cancel</button>
            )}
            {b.status === 'cancelled' && <span className="badge badge-muted">Cancelled</span>}
          </li>
        ))}
      </ul>
    )
  }

  return (
    <div>
      <h1>My bookings</h1>
      {error && <p className="error-text">{error}</p>}
      <h2>Upcoming</h2>
      {renderList(active, true)}
      <h2>Past</h2>
      {renderList(past, false)}
    </div>
  )
}
