# Outlook Email Summary Agent

Automated agent that scans your Outlook inbox overnight (8pm–6am) and sends you a prioritized summary of the highest-leverage emails each morning, powered by Claude.

## How It Works

1. **Fetches** emails from your Outlook inbox via Microsoft Graph API
2. **Analyzes** them with Claude to identify high-leverage items (action required, decisions, deadlines)
3. **Sends** a formatted summary email to your inbox before you start your day

## Setup

### Prerequisites

- Python 3.10+
- Microsoft 365 work account
- Azure AD app registration (admin creates once for the org)
- Anthropic API key

### 1. Azure AD App Registration (Admin — One Time)

1. Go to [Azure Portal](https://portal.azure.com) → Azure Active Directory → App registrations → New registration
2. Name: `Email Summary Agent`
3. Supported account types: "Accounts in this organizational directory only"
4. Redirect URI: Select "Public client/native (mobile & desktop)" → `http://localhost:8400`
5. After creation, note the **Application (client) ID** and **Directory (tenant) ID**
6. Go to API permissions → Add a permission → Microsoft Graph → Delegated permissions:
   - `Mail.Read`
   - `Mail.Send`
7. Click "Grant admin consent" (or each user will consent individually)

### 2. Local Setup

```bash
git clone <this-repo>
cd outlook-email-summary-agent
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your AZURE_CLIENT_ID, AZURE_TENANT_ID, ANTHROPIC_API_KEY
```

### 3. User Onboarding

Each person runs this once:

```bash
python onboard.py
```

This opens a browser for Microsoft 365 sign-in. After auth, the agent can read your mail.

To export your refresh token for GitHub Actions:

```bash
python onboard.py --export-token
```

### 4. Run Locally (Test)

```bash
python -m src.agent
```

### 5. Deploy via GitHub Actions (Production)

Add these secrets to your GitHub repo (Settings → Secrets and variables → Actions):

| Secret | Value |
|--------|-------|
| `AZURE_CLIENT_ID` | From your Azure AD app registration |
| `AZURE_TENANT_ID` | Your Azure AD tenant ID |
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `USER_TOKENS` | JSON: `{"user1": "refresh_token_1", "user2": "refresh_token_2"}` |

The workflow runs daily at 6:15 AM UTC. Edit `.github/workflows/daily-summary.yml` to change the schedule.

To test manually: Actions tab → "Daily Email Summary" → Run workflow.

## Adding a New User

1. They run `python onboard.py --export-token`
2. Copy their refresh token
3. Add it to the `USER_TOKENS` secret: `{"existing_user": "...", "new_user": "new_token"}`

## Configuration

| Env Variable | Default | Description |
|-------------|---------|-------------|
| `SCAN_START_HOUR` | `20` | Start of scan window (24h, e.g., 20 = 8pm) |
| `SCAN_END_HOUR` | `6` | End of scan window (24h, e.g., 6 = 6am) |
| `MAX_EMAILS_TO_SCAN` | `200` | Max emails to fetch per user |
| `MAX_EMAILS_IN_SUMMARY` | `15` | Max emails to include in summary |
| `CLAUDE_MODEL` | `claude-sonnet-4-20250514` | Claude model to use |

## Project Structure

```
├── src/
│   ├── agent.py           # Main orchestration loop
│   ├── outlook_client.py  # Microsoft Graph API client
│   ├── summarizer.py      # Claude-powered email summarization
│   └── config.py          # Configuration management
├── onboard.py             # User self-service authentication
├── .github/workflows/
│   └── daily-summary.yml  # GitHub Actions cron job
├── requirements.txt
├── .env.example
└── README.md
```
