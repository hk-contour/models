"""Microsoft Graph API client for Outlook email access."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import msal
import requests

from .config import Config

logger = logging.getLogger(__name__)


class OutlookClient:
    """Handles Microsoft Graph API auth and email operations."""

    def __init__(self, config: Config):
        self.config = config
        self.graph_url = config.graph_base_url

    def _get_msal_app(self) -> msal.PublicClientApplication:
        """Create MSAL public client app for delegated auth."""
        authority = f"https://login.microsoftonline.com/{self.config.azure_tenant_id}"
        return msal.PublicClientApplication(
            self.config.azure_client_id,
            authority=authority,
        )

    def _token_path(self, user_id: str) -> Path:
        """Path to stored token cache for a user."""
        self.config.tokens_dir.mkdir(parents=True, exist_ok=True)
        return self.config.tokens_dir / f"{user_id}.json"

    def _load_token_cache(self, user_id: str) -> msal.SerializableTokenCache:
        """Load token cache from disk."""
        cache = msal.SerializableTokenCache()
        token_file = self._token_path(user_id)
        if token_file.exists():
            cache.deserialize(token_file.read_text())
        return cache

    def _save_token_cache(self, user_id: str, cache: msal.SerializableTokenCache):
        """Save token cache to disk."""
        token_file = self._token_path(user_id)
        token_file.write_text(cache.serialize())

    def authenticate_interactive(self, user_id: str) -> str:
        """Interactive browser-based auth for onboarding. Returns user display name."""
        cache = self._load_token_cache(user_id)
        app = msal.PublicClientApplication(
            self.config.azure_client_id,
            authority=f"https://login.microsoftonline.com/{self.config.azure_tenant_id}",
            token_cache=cache,
        )

        result = app.acquire_token_interactive(
            scopes=self.config.graph_scopes,
            port=self.config.redirect_port,
        )

        if "access_token" not in result:
            error = result.get("error_description", result.get("error", "Unknown error"))
            raise RuntimeError(f"Authentication failed: {error}")

        self._save_token_cache(user_id, cache)

        # Fetch user profile to confirm
        headers = {"Authorization": f"Bearer {result['access_token']}"}
        profile = requests.get(f"{self.graph_url}/me", headers=headers, timeout=10)
        profile.raise_for_status()
        return profile.json().get("displayName", user_id)

    def get_access_token(self, user_id: str) -> str:
        """Get a valid access token for a user, refreshing if needed."""
        cache = self._load_token_cache(user_id)
        app = msal.PublicClientApplication(
            self.config.azure_client_id,
            authority=f"https://login.microsoftonline.com/{self.config.azure_tenant_id}",
            token_cache=cache,
        )

        accounts = app.get_accounts()
        if not accounts:
            raise RuntimeError(
                f"No cached credentials for user '{user_id}'. "
                "Run 'python onboard.py' to authenticate."
            )

        result = app.acquire_token_silent(
            scopes=self.config.graph_scopes,
            account=accounts[0],
        )

        if not result or "access_token" not in result:
            raise RuntimeError(
                f"Token refresh failed for user '{user_id}'. "
                "Run 'python onboard.py' to re-authenticate."
            )

        self._save_token_cache(user_id, cache)
        return result["access_token"]

    def get_access_token_from_refresh(self, refresh_token: str) -> tuple[str, str]:
        """Get access token from a refresh token (for GitHub Actions secrets flow).

        Returns (access_token, new_refresh_token).
        """
        authority = f"https://login.microsoftonline.com/{self.config.azure_tenant_id}"
        app = msal.PublicClientApplication(
            self.config.azure_client_id,
            authority=authority,
        )

        result = app.acquire_token_by_refresh_token(
            refresh_token,
            scopes=self.config.graph_scopes,
        )

        if "access_token" not in result:
            error = result.get("error_description", result.get("error", "Unknown error"))
            raise RuntimeError(f"Token refresh failed: {error}")

        new_refresh = result.get("refresh_token", refresh_token)
        return result["access_token"], new_refresh

    def fetch_emails(
        self,
        access_token: str,
        after: datetime,
        before: datetime,
        max_results: int = 200,
    ) -> list[dict]:
        """Fetch emails received within the given time window.

        Returns list of email dicts with: id, subject, from, receivedDateTime,
        bodyPreview, body, importance, isRead, hasAttachments.
        """
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Prefer": 'outlook.body-content-type="text"',
        }

        after_iso = after.strftime("%Y-%m-%dT%H:%M:%SZ")
        before_iso = before.strftime("%Y-%m-%dT%H:%M:%SZ")

        params = {
            "$filter": (
                f"receivedDateTime ge {after_iso} "
                f"and receivedDateTime lt {before_iso}"
            ),
            "$orderby": "receivedDateTime desc",
            "$top": min(max_results, 50),  # Graph API max per page
            "$select": (
                "id,subject,from,receivedDateTime,bodyPreview,"
                "body,importance,isRead,hasAttachments,conversationId"
            ),
        }

        emails = []
        url = f"{self.graph_url}/me/mailFolders/inbox/messages"

        while url and len(emails) < max_results:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            for msg in data.get("value", []):
                emails.append(self._parse_email(msg))

            url = data.get("@odata.nextLink")
            params = None  # nextLink includes params

        return emails[:max_results]

    def send_email(self, access_token: str, to_email: str, subject: str, body_html: str):
        """Send an email via Microsoft Graph API."""
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        message = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": "HTML",
                    "content": body_html,
                },
                "toRecipients": [
                    {"emailAddress": {"address": to_email}}
                ],
            }
        }

        resp = requests.post(
            f"{self.graph_url}/me/sendMail",
            headers=headers,
            json=message,
            timeout=30,
        )
        resp.raise_for_status()
        logger.info(f"Summary email sent to {to_email}")

    def get_user_email(self, access_token: str) -> str:
        """Get the authenticated user's email address."""
        headers = {"Authorization": f"Bearer {access_token}"}
        resp = requests.get(f"{self.graph_url}/me", headers=headers, timeout=10)
        resp.raise_for_status()
        return resp.json().get("mail") or resp.json().get("userPrincipalName", "")

    @staticmethod
    def _parse_email(msg: dict) -> dict:
        """Parse a Graph API message into a clean dict."""
        from_info = msg.get("from", {}).get("emailAddress", {})
        body_text = msg.get("body", {}).get("content", "")

        # Truncate very long emails to save tokens
        if len(body_text) > 3000:
            body_text = body_text[:3000] + "\n... [truncated]"

        return {
            "id": msg.get("id", ""),
            "subject": msg.get("subject", "(no subject)"),
            "from_name": from_info.get("name", "Unknown"),
            "from_email": from_info.get("address", ""),
            "received_at": msg.get("receivedDateTime", ""),
            "preview": msg.get("bodyPreview", ""),
            "body": body_text,
            "importance": msg.get("importance", "normal"),
            "is_read": msg.get("isRead", False),
            "has_attachments": msg.get("hasAttachments", False),
            "conversation_id": msg.get("conversationId", ""),
        }


def get_enrolled_users(config: Config) -> list[str]:
    """Get list of enrolled user IDs from the tokens directory."""
    if not config.tokens_dir.exists():
        return []
    return [
        f.stem for f in config.tokens_dir.glob("*.json")
    ]
