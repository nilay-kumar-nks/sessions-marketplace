import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { sessions } from '../api/resources'

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export default function Catalog() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    sessions
      .list()
      .then((data) => setItems(data.results ?? data))
      .catch((err) => setError(err.detail))
  }, [])

  if (error) return <p className="error-text">{error}</p>
  if (!items) return <p>Loading sessions…</p>
  if (items.length === 0) return <p className="muted">No sessions yet. Check back soon.</p>

  return (
    <div>
      <h1>Browse sessions</h1>
      <div className="card-grid">
        {items.map((s) => (
          <Link to={`/sessions/${s.id}`} key={s.id} className="session-card">
            <h3>{s.title}</h3>
            <p className="muted">by {s.creator_username}</p>
            <p>{formatDate(s.start_time)}</p>
            <p>
              {s.remaining_seats > 0 ? (
                <span className="badge badge-ok">{s.remaining_seats} seat(s) left</span>
              ) : (
                <span className="badge badge-full">Full</span>
              )}
              {s.has_started && <span className="badge badge-muted">Started</span>}
            </p>
          </Link>
        ))}
      </div>
    </div>
  )
}
