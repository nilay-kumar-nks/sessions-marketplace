"""
Minimal OAuth "authorization code" exchange for Google and GitHub.

We deliberately do NOT pull in a heavy library (django-allauth /
python-social-auth). The flow is only three HTTP calls per provider, and
writing it by hand makes it obvious to a reviewer exactly what data we trust
from the provider and how a local User gets created — see DECISIONS.md for
why this was chosen over a full auth framework.

Frontend responsibility: redirect the browser to the provider's consent
screen and capture the `code` query param on the redirect back.
Backend responsibility (this module): exchange that code for a token, then
call the provider's "who am I" endpoint, normalize the result, and hand it
to accounts.views to create/fetch the local User.
"""
import requests
from django.conf import settings


class OAuthError(Exception):
    pass


def exchange_google_code(code: str) -> dict:
    token_resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if token_resp.status_code != 200:
        raise OAuthError(f"Google token exchange failed: {token_resp.text}")

    access_token = token_resp.json().get("access_token")
    if not access_token:
        raise OAuthError("Google did not return an access token")

    userinfo_resp = requests.get(
        "https://www.googleapis.com/oauth2/v3/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    if userinfo_resp.status_code != 200:
        raise OAuthError(f"Google userinfo fetch failed: {userinfo_resp.text}")

    data = userinfo_resp.json()
    return {
        "provider": "google",
        "provider_id": data["sub"],
        "email": data.get("email", ""),
        "name": data.get("name", data.get("email", "google_user")),
        "avatar_url": data.get("picture", ""),
    }


def exchange_github_code(code: str) -> dict:
    token_resp = requests.post(
        "https://github.com/login/oauth/access_token",
        data={
            "code": code,
            "client_id": settings.GITHUB_OAUTH_CLIENT_ID,
            "client_secret": settings.GITHUB_OAUTH_CLIENT_SECRET,
            "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
        },
        headers={"Accept": "application/json"},
        timeout=10,
    )
    if token_resp.status_code != 200:
        raise OAuthError(f"GitHub token exchange failed: {token_resp.text}")

    payload = token_resp.json()
    access_token = payload.get("access_token")
    if not access_token:
        raise OAuthError(f"GitHub did not return an access token: {payload}")

    user_resp = requests.get(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"},
        timeout=10,
    )
    if user_resp.status_code != 200:
        raise OAuthError(f"GitHub user fetch failed: {user_resp.text}")
    data = user_resp.json()

    email = data.get("email")
    if not email:
        # Public profile may hide email; ask the dedicated emails endpoint.
        emails_resp = requests.get(
            "https://api.github.com/user/emails",
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"},
            timeout=10,
        )
        if emails_resp.status_code == 200:
            emails = emails_resp.json()
            primary = next((e for e in emails if e.get("primary")), emails[0] if emails else None)
            email = primary["email"] if primary else f"{data['login']}@users.noreply.github.com"
        else:
            email = f"{data['login']}@users.noreply.github.com"

    return {
        "provider": "github",
        "provider_id": str(data["id"]),
        "email": email,
        "name": data.get("name") or data["login"],
        "avatar_url": data.get("avatar_url", ""),
    }


def exchange_code(provider: str, code: str) -> dict:
    if provider == "google":
        return exchange_google_code(code)
    if provider == "github":
        return exchange_github_code(code)
    raise OAuthError(f"Unsupported provider: {provider}")
