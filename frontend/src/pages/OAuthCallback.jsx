import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { auth } from '../api/resources'
import { useAuth } from '../context/AuthContext'

export default function OAuthCallback() {
  const { provider } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { setUser } = useAuth()
  const [error, setError] = useState(null)

  useEffect(() => {
    const code = searchParams.get('code')
    const providerError = searchParams.get('error')

    // Case 1: the user cancelled at the provider's consent screen, or the
    // provider itself failed. Surface this gracefully instead of a blank
    // screen or a raw redirect loop.
    if (providerError) {
      setError(
        providerError === 'access_denied'
          ? 'You cancelled sign-in. No account changes were made.'
          : `Sign-in failed: ${providerError}`
      )
      return
    }

    if (!code) {
      setError('No authorization code was returned. Please try signing in again.')
      return
    }

    auth
      .oauthCallback(provider, code)
      .then((user) => {
        setUser(user)
        navigate('/', { replace: true })
      })
      .catch((err) => {
        // Case 2: backend rejected the code (expired/already used/provider
        // outage). Also a clean, actionable message rather than a crash.
        setError(err.detail || 'Sign-in failed. Please try again.')
      })
  }, [provider, searchParams, navigate, setUser])

  if (error) {
    return (
      <div className="centered-card">
        <h2>Sign-in problem</h2>
        <p className="error-text">{error}</p>
        <button className="btn" onClick={() => navigate('/login', { replace: true })}>
          Back to sign in
        </button>
      </div>
    )
  }

  return (
    <div className="centered-card">
      <p>Finishing sign-in…</p>
    </div>
  )
}
