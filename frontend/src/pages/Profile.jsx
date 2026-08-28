import { useState } from 'react'
import { auth } from '../api/resources'
import { useAuth } from '../context/AuthContext'

export default function Profile() {
  const { user, setUser } = useAuth()
  const [form, setForm] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || '',
    bio: user?.bio || '',
  })
  const [saved, setSaved] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    const updated = await auth.updateProfile(form)
    setUser(updated)
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  return (
    <div className="centered-card">
      <h1>Your profile</h1>
      <p className="muted">Signed in as {user?.email} ({user?.role})</p>
      <form className="session-form" onSubmit={submit}>
        <label>
          First name
          <input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />
        </label>
        <label>
          Last name
          <input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />
        </label>
        <label>
          Bio
          <textarea value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} />
        </label>
        <button className="btn" type="submit">Save</button>
        {saved && <span className="success-text"> Saved!</span>}
      </form>
    </div>
  )
}
