"""Configuration for the Outlook Email Summary Agent."""

import os
from dataclasses import dataclass, field
from pathlib import Path

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent


@dataclass
class Config:
    # Azure AD App Registration
    azure_client_id: str = ""
    azure_tenant_id: str = ""
    azure_client_secret: str = ""  # Only needed for app-level auth

    # Anthropic
    anthropic_api_key: str = ""

    # Email scanning window (24-hour format)
    scan_start_hour: int = 20  # 8pm
    scan_end_hour: int = 6  # 6am next day

    # Summary settings
    max_emails_to_scan: int = 200
    max_emails_in_summary: int = 15
    model: str = "claude-sonnet-4-20250514"

    # Token storage
    tokens_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "users")

    # Microsoft Graph API
    graph_base_url: str = "https://graph.microsoft.com/v1.0"
    graph_scopes: list = field(
        default_factory=lambda: [
            "https://graph.microsoft.com/Mail.Read",
            "https://graph.microsoft.com/Mail.Send",
        ]
    )

    # OAuth redirect for onboarding
    redirect_port: int = 8400
    redirect_uri: str = "http://localhost:8400"

    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables."""
        config = cls(
            azure_client_id=os.environ.get("AZURE_CLIENT_ID", ""),
            azure_tenant_id=os.environ.get("AZURE_TENANT_ID", ""),
            azure_client_secret=os.environ.get("AZURE_CLIENT_SECRET", ""),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        )

        if scan_start := os.environ.get("SCAN_START_HOUR"):
            config.scan_start_hour = int(scan_start)
        if scan_end := os.environ.get("SCAN_END_HOUR"):
            config.scan_end_hour = int(scan_end)
        if max_scan := os.environ.get("MAX_EMAILS_TO_SCAN"):
            config.max_emails_to_scan = int(max_scan)
        if max_summary := os.environ.get("MAX_EMAILS_IN_SUMMARY"):
            config.max_emails_in_summary = int(max_summary)
        if model := os.environ.get("CLAUDE_MODEL"):
            config.model = model

        return config

    def validate(self) -> list[str]:
        """Return list of missing required config values."""
        errors = []
        if not self.azure_client_id:
            errors.append("AZURE_CLIENT_ID is required")
        if not self.azure_tenant_id:
            errors.append("AZURE_TENANT_ID is required")
        if not self.anthropic_api_key:
            errors.append("ANTHROPIC_API_KEY is required")
        return errors
