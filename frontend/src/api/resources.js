import { api, setTokens } from './client'

export const auth = {
  async oauthCallback(provider, code) {
    const data = await api.post(`/auth/${provider}/callback/`, { code }, { auth: false })
    setTokens({ access: data.access, refresh: data.refresh })
    return data.user
  },
  me: () => api.get('/users/me/'),
  updateProfile: (patch) => api.patch('/users/me/', patch),
  becomeCreator: () => api.post('/users/me/become-creator/', {}),
  logout: () => setTokens(null),
}

export const sessions = {
  list: () => api.get('/sessions/'),
  retrieve: (id) => api.get(`/sessions/${id}/`),
  mine: () => api.get('/sessions/mine/'),
  create: (payload) => api.post('/sessions/', payload),
  update: (id, patch) => api.patch(`/sessions/${id}/`, patch),
  remove: (id) => api.delete(`/sessions/${id}/`),
}

export const bookings = {
  list: (when) => api.get(`/bookings/${when ? `?when=${when}` : ''}`),
  create: (sessionId) => api.post('/bookings/', { session: sessionId }),
  cancel: (id) => api.post(`/bookings/${id}/cancel/`, {}),
}
