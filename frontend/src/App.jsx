import { Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Navbar from './components/Navbar'
import Login from './pages/Login'
import OAuthCallback from './pages/OAuthCallback'
import Catalog from './pages/Catalog'
import SessionDetail from './pages/SessionDetail'
import CreatorDashboard from './pages/CreatorDashboard'
import MyBookings from './pages/MyBookings'
import Profile from './pages/Profile'

function RequireAuth({ children }) {
  const { isAuthenticated, loading } = useAuth()
  if (loading) return <p className="centered-card">Loading…</p>
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return children
}

function Shell() {
  const { loading } = useAuth()
  return (
    <div className="app-shell">
      <Navbar />
      <main className="main-content">
        {loading ? (
          <p>Loading…</p>
        ) : (
          <Routes>
            <Route path="/" element={<Catalog />} />
            <Route path="/login" element={<Login />} />
            <Route path="/auth/:provider/callback" element={<OAuthCallback />} />
            <Route path="/sessions/:id" element={<SessionDetail />} />
            <Route path="/dashboard" element={<RequireAuth><CreatorDashboard /></RequireAuth>} />
            <Route path="/bookings" element={<RequireAuth><MyBookings /></RequireAuth>} />
            <Route path="/profile" element={<RequireAuth><Profile /></RequireAuth>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        )}
      </main>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  )
}
