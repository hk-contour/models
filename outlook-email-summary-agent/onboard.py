#!/usr/bin/env python3
"""Self-service onboarding script.

Each user runs this once to authenticate with their Microsoft 365 account.
Their refresh token is cached locally so the agent can access their mailbox.

Usage:
    python onboard.py
    python onboard.py --user-id alice       # custom user ID
    python onboard.py --export-token        # print refresh token for GitHub Actions
"""

import argparse
import json
import sys

from dotenv import load_dotenv

load_dotenv()

from src.config import Config
from src.outlook_client import OutlookClient


def main():
    parser = argparse.ArgumentParser(description="Enroll in the email summary agent")
    parser.add_argument(
        "--user-id",
        default=None,
        help="Custom user identifier (default: prompted)",
    )
    parser.add_argument(
        "--export-token",
        action="store_true",
        help="After auth, print the refresh token for use in GitHub Actions secrets",
    )
    args = parser.parse_args()

    config = Config.from_env()

    if not config.azure_client_id or not config.azure_tenant_id:
        print("Error: AZURE_CLIENT_ID and AZURE_TENANT_ID must be set.")
        print("Copy .env.example to .env and fill in your Azure AD app details.")
        sys.exit(1)

    # Get user ID
    user_id = args.user_id
    if not user_id:
        user_id = input("Enter a user ID (e.g., your first name or alias): ").strip()
        if not user_id:
            print("User ID cannot be empty.")
            sys.exit(1)

    # Sanitize
    user_id = user_id.lower().replace(" ", "-")

    print(f"\nUser ID: {user_id}")
    print("Opening browser for Microsoft 365 authentication...")
    print("Sign in with your work account.\n")

    client = OutlookClient(config)

    try:
        display_name = client.authenticate_interactive(user_id)
    except Exception as e:
        print(f"\nAuthentication failed: {e}")
        sys.exit(1)

    print(f"\n✅ Successfully authenticated as: {display_name}")
    print(f"   Token cached at: {config.tokens_dir / f'{user_id}.json'}")
    print("   You'll receive daily email summaries starting tomorrow.\n")

    if args.export_token:
        # Extract refresh token from the cached token file
        token_file = config.tokens_dir / f"{user_id}.json"
        cache_data = json.loads(token_file.read_text())

        refresh_tokens = cache_data.get("RefreshToken", {})
        if refresh_tokens:
            token = list(refresh_tokens.values())[0].get("secret", "")
            print("─" * 60)
            print("REFRESH TOKEN (add this to your GitHub Actions secrets):")
            print("─" * 60)
            print(token)
            print("─" * 60)
            print(
                "\nTo use in GitHub Actions, add this as part of the USER_TOKENS secret:"
            )
            print(f'  {{"{user_id}": "<paste token here>"}}\n')
        else:
            print("Warning: No refresh token found in cache. Re-run onboarding.")


if __name__ == "__main__":
    main()
