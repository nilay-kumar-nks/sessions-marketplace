import { useEffect, useState } from 'react'
import { auth, sessions } from '../api/resources'
import { useAuth } from '../context/AuthContext'

const emptyForm = {
  title: '',
  description: '',
  start_time: '',
  duration_minutes: 60,
  capacity: 1,
  price_cents: 0,
  location: 'Online',
}

export default function CreatorDashboard() {
  const { isCreator, refreshUser } = useAuth()
  const [mine, setMine] = useState(null)
  const [form, setForm] = useState(emptyForm)
  const [editingId, setEditingId] = useState(null)
  const [error, setError] = useState(null)
  const [becoming, setBecoming] = useState(false)

  const load = () =>
    sessions
      .mine()
      .then((data) => setMine(data.results ?? data))
      .catch((e) => setError(e.detail))

  useEffect(() => {
    if (isCreator) load()
  }, [isCreator])

  const handleBecomeCreator = async () => {
    setBecoming(true)
    await auth.becomeCreator()
    await refreshUser()
    setBecoming(false)
  }

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    const payload = { ...form, duration_minutes: Number(form.duration_minutes), capacity: Number(form.capacity), price_cents: Number(form.price_cents) }
    try {
      if (editingId) {
        await sessions.update(editingId, payload)
      } else {
        await sessions.create(payload)
      }
      setForm(emptyForm)
      setEditingId(null)
      load()
    } catch (err) {
      setError(err.detail)
    }
  }

  const startEdit = (s) => {
    setEditingId(s.id)
    setForm({
      title: s.title,
      description: s.description,
      start_time: s.start_time.slice(0, 16),
      duration_minutes: s.duration_minutes,
      capacity: s.capacity,
      price_cents: s.price_cents,
      location: s.location,
    })
  }

  const remove = async (id) => {
    if (!confirm('Delete this session?')) return
    await sessions.remove(id)
    load()
  }

  if (!isCreator) {
    return (
      <div className="centered-card">
        <h2>Become a Creator</h2>
        <p className="muted">Creators can publish and manage their own sessions.</p>
        <button className="btn" disabled={becoming} onClick={handleBecomeCreator}>
          {becoming ? 'Working…' : 'Become a creator'}
        </button>
      </div>
    )
  }

  return (
    <div>
      <h1>Your sessions</h1>

      <form className="session-form" onSubmit={submit}>
        <h3>{editingId ? 'Edit session' : 'Create a session'}</h3>
        {error && <p className="error-text">{error}</p>}
        <input required placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <textarea placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <label>
          Start time
          <input required type="datetime-local" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} />
        </label>
        <label>
          Duration (minutes)
          <input required type="number" min="15" value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} />
        </label>
        <label>
          Capacity
          <input required type="number" min="1" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} />
        </label>
        <input placeholder="Location" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
        <div className="form-actions">
          <button className="btn" type="submit">{editingId ? 'Save changes' : 'Create session'}</button>
          {editingId && (
            <button type="button" className="btn btn-secondary" onClick={() => { setEditingId(null); setForm(emptyForm) }}>
              Cancel
            </button>
          )}
        </div>
      </form>

      <h2>Your published sessions</h2>
      {!mine ? (
        <p>Loading…</p>
      ) : mine.length === 0 ? (
        <p className="muted">You haven't created any sessions yet.</p>
      ) : (
        <table className="table">
          <thead>
            <tr><th>Title</th><th>Start</th><th>Bookings</th><th></th></tr>
          </thead>
          <tbody>
            {mine.map((s) => (
              <tr key={s.id}>
                <td>{s.title}</td>
                <td>{new Date(s.start_time).toLocaleString()}</td>
                <td>{s.confirmed_bookings_count} / {s.capacity}</td>
                <td>
                  <button className="btn btn-small" onClick={() => startEdit(s)}>Edit</button>
                  <button className="btn btn-small btn-danger" onClick={() => remove(s.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
