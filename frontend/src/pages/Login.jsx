import { redirectToGoogle, redirectToGitHub } from '../api/oauth'

export default function Login() {
  return (
    <div className="centered-card">
      <h1>Sessions Marketplace</h1>
      <p className="muted">Sign in to browse and book sessions, or become a creator.</p>
      <div className="oauth-buttons">
        <button className="btn btn-google" onClick={redirectToGoogle}>
          Continue with Google
        </button>
        <button className="btn btn-github" onClick={redirectToGitHub}>
          Continue with GitHub
        </button>
      </div>
    </div>
  )
}
