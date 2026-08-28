import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

export default function Navbar() {
  const { isAuthenticated, isCreator, user, logout } = useAuth()
  const navigate = useNavigate()

  return (
    <nav className="navbar">
      <Link to="/" className="brand">Sessions Marketplace</Link>
      <div className="nav-links">
        <Link to="/">Browse</Link>
        {isAuthenticated && <Link to="/bookings">My bookings</Link>}
        {isAuthenticated && <Link to="/dashboard">{isCreator ? 'Dashboard' : 'Become a creator'}</Link>}
        {isAuthenticated ? (
          <>
            <Link to="/profile">{user?.username}</Link>
            <button
              className="btn btn-small"
              onClick={() => {
                logout()
                navigate('/login')
              }}
            >
              Sign out
            </button>
          </>
        ) : (
          <Link to="/login">Sign in</Link>
        )}
      </div>
    </nav>
  )
}
