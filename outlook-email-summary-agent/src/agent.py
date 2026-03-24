"""Main orchestration: fetch emails → summarize → send summary for each user."""

import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from .config import Config
from .outlook_client import OutlookClient, get_enrolled_users
from .summarizer import summarize_emails, summary_to_html

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def compute_time_window(config: Config) -> tuple[datetime, datetime]:
    """Compute the email scanning window based on config.

    If scan_start_hour > scan_end_hour (e.g., 20:00 to 06:00),
    the window spans overnight: yesterday at start_hour to today at end_hour.
    """
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if config.scan_start_hour > config.scan_end_hour:
        # Overnight window: e.g., 8pm yesterday to 6am today
        start = (today - timedelta(days=1)).replace(hour=config.scan_start_hour)
        end = today.replace(hour=config.scan_end_hour)
    else:
        # Same-day window
        start = today.replace(hour=config.scan_start_hour)
        end = today.replace(hour=config.scan_end_hour)

    return start, end


def process_user_with_token_file(
    user_id: str,
    client: OutlookClient,
    config: Config,
    start: datetime,
    end: datetime,
):
    """Process a single user using their stored token cache file."""
    logger.info(f"Processing user: {user_id}")

    access_token = client.get_access_token(user_id)
    _process_user(access_token, client, config, start, end, user_id)


def process_user_with_refresh_token(
    user_id: str,
    refresh_token: str,
    client: OutlookClient,
    config: Config,
    start: datetime,
    end: datetime,
) -> str | None:
    """Process a single user using a refresh token (GitHub Actions flow).

    Returns the new refresh token if it was rotated, else None.
    """
    logger.info(f"Processing user: {user_id}")

    access_token, new_refresh = client.get_access_token_from_refresh(refresh_token)
    _process_user(access_token, client, config, start, end, user_id)

    if new_refresh != refresh_token:
        logger.info(f"Refresh token rotated for {user_id}")
        return new_refresh
    return None


def _process_user(
    access_token: str,
    client: OutlookClient,
    config: Config,
    start: datetime,
    end: datetime,
    user_id: str,
):
    """Core logic: fetch → summarize → send for one user."""
    # Get user's email
    user_email = client.get_user_email(access_token)
    logger.info(f"User email: {user_email}")

    # Fetch emails
    emails = client.fetch_emails(
        access_token=access_token,
        after=start,
        before=end,
        max_results=config.max_emails_to_scan,
    )
    logger.info(f"Found {len(emails)} emails in scan window")

    # Summarize
    start_str = start.strftime("%I:%M %p")
    end_str = end.strftime("%I:%M %p")
    summary_md = summarize_emails(emails, config, start_str, end_str)

    # Convert to HTML and send
    summary_html = summary_to_html(summary_md)
    date_str = start.strftime("%b %d")
    subject = f"📬 Overnight Email Summary — {date_str}"

    client.send_email(
        access_token=access_token,
        to_email=user_email,
        subject=subject,
        body_html=summary_html,
    )
    logger.info(f"Summary sent to {user_email}")


def run_from_token_files():
    """Run agent for all users with local token cache files."""
    config = Config.from_env()
    errors = config.validate()
    if errors:
        logger.error(f"Config errors: {', '.join(errors)}")
        sys.exit(1)

    client = OutlookClient(config)
    start, end = compute_time_window(config)
    logger.info(f"Scan window: {start.isoformat()} to {end.isoformat()}")

    users = get_enrolled_users(config)
    if not users:
        logger.warning("No enrolled users found. Run 'python onboard.py' first.")
        sys.exit(0)

    logger.info(f"Processing {len(users)} enrolled user(s)")

    failed = []
    for user_id in users:
        try:
            process_user_with_token_file(user_id, client, config, start, end)
        except Exception as e:
            logger.error(f"Failed to process {user_id}: {e}")
            failed.append(user_id)

    if failed:
        logger.error(f"Failed users: {', '.join(failed)}")
        sys.exit(1)

    logger.info("All users processed successfully")


def run_from_github_secrets():
    """Run agent using refresh tokens from GitHub Actions secrets.

    Expects environment variables:
    - USER_TOKENS: JSON string mapping user_id -> refresh_token
      e.g., {"alice": "0.ARwA...", "bob": "0.ARwA..."}
    """
    config = Config.from_env()
    errors = config.validate()
    if errors:
        logger.error(f"Config errors: {', '.join(errors)}")
        sys.exit(1)

    tokens_json = os.environ.get("USER_TOKENS", "{}")
    try:
        user_tokens = json.loads(tokens_json)
    except json.JSONDecodeError:
        logger.error("USER_TOKENS is not valid JSON")
        sys.exit(1)

    if not user_tokens:
        logger.warning("No user tokens found in USER_TOKENS env var")
        sys.exit(0)

    client = OutlookClient(config)
    start, end = compute_time_window(config)
    logger.info(f"Scan window: {start.isoformat()} to {end.isoformat()}")
    logger.info(f"Processing {len(user_tokens)} user(s)")

    failed = []
    rotated_tokens = {}

    for user_id, refresh_token in user_tokens.items():
        try:
            new_token = process_user_with_refresh_token(
                user_id, refresh_token, client, config, start, end
            )
            if new_token:
                rotated_tokens[user_id] = new_token
        except Exception as e:
            logger.error(f"Failed to process {user_id}: {e}")
            failed.append(user_id)

    if rotated_tokens:
        logger.warning(
            f"⚠️  Refresh tokens rotated for: {', '.join(rotated_tokens.keys())}. "
            "Update the USER_TOKENS secret in GitHub."
        )

    if failed:
        logger.error(f"Failed users: {', '.join(failed)}")
        sys.exit(1)

    logger.info("All users processed successfully")


if __name__ == "__main__":
    mode = os.environ.get("RUN_MODE", "token_files")
    if mode == "github_secrets":
        run_from_github_secrets()
    else:
        run_from_token_files()
