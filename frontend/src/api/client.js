const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api'

const TOKEN_KEY = 'sm_tokens' // { access, refresh }

export function getTokens() {
  const raw = localStorage.getItem(TOKEN_KEY)
  return raw ? JSON.parse(raw) : null
}

export function setTokens(tokens) {
  if (tokens) {
    localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens))
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

class ApiError extends Error {
  constructor(status, code, detail) {
    super(typeof detail === 'string' ? detail : JSON.stringify(detail))
    this.status = status
    this.code = code
    this.detail = detail
  }
}

async function refreshAccessToken() {
  const tokens = getTokens()
  if (!tokens?.refresh) throw new ApiError(401, 'no_refresh_token', 'Not signed in')

  const resp = await fetch(`${API_BASE}/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: tokens.refresh }),
  })
  if (!resp.ok) {
    setTokens(null)
    throw new ApiError(401, 'refresh_failed', 'Session expired, please sign in again')
  }
  const data = await resp.json()
  const newTokens = { access: data.access, refresh: data.refresh || tokens.refresh }
  setTokens(newTokens)
  return newTokens
}

/**
 * Core request helper. On a 401 from an expired access token, transparently
 * refreshes once and retries — the user should never see a spurious logout
 * just because their access token (15 min lifetime) happened to expire
 * mid-session while the refresh token is still valid.
 */
async function request(path, { method = 'GET', body, auth = true, _retried = false } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth) {
    const tokens = getTokens()
    if (tokens?.access) headers['Authorization'] = `Bearer ${tokens.access}`
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (resp.status === 204) return null

  let payload = null
  try {
    payload = await resp.json()
  } catch {
    payload = null
  }

  if (resp.ok) return payload

  const code = payload?.error?.code || payload?.code
  const detail = payload?.error?.detail || payload?.detail || 'Request failed'

  if (resp.status === 401 && auth && !_retried) {
    try {
      await refreshAccessToken()
      return request(path, { method, body, auth, _retried: true })
    } catch {
      throw new ApiError(401, 'session_expired', 'Your session has expired. Please sign in again.')
    }
  }

  throw new ApiError(resp.status, code, detail)
}

export const api = {
  get: (path, opts) => request(path, { ...opts, method: 'GET' }),
  post: (path, body, opts) => request(path, { ...opts, method: 'POST', body }),
  patch: (path, body, opts) => request(path, { ...opts, method: 'PATCH', body }),
  delete: (path, opts) => request(path, { ...opts, method: 'DELETE' }),
}

export { ApiError, API_BASE }
