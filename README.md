# SF Sidekick

Multi-tenant Salesforce AI Agent Platform delivered via WhatsApp, Telegram, and MS Teams.

## Overview

SF Sidekick gives each Salesforce user a personalized, tightly-scoped CRM assistant. The agent operates **only** on Salesforce data the user is authorized to see, using their own OAuth token for row-level security enforcement.

### Key Features

- 🔒 **4-Layer Security Model**: System prompt → Tool whitelist → Guardrails middleware → Salesforce row-level security
- 🎯 **Salesforce-Only Scope**: No web search, no code execution, no file access
- 💬 **Multi-Channel Delivery**: WhatsApp (Twilio), Telegram, MS Teams (planned)
- ⚙️ **Per-User Configuration**: Tone, response length, allowed objects/actions
- 🤖 **8 Core SF Tools**: Query, CRUD operations, search, activity logging
- 📊 **Conversation Memory**: 30-day retention per user
- 🛡️ **Guardrails**: Input classifier, SOQL sandbox, output validator

## Architecture

```
┌─────────────────────────────────────────────┐
│  AVA CONTROL PLANE                          │
│  users[], templates[], guardrails, cron     │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  FASTAPI AGENT SERVICE                      │
│  Per-request: load user config + SF token   │
│  OpenRouter LLM + SF Tools                  │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  SALESFORCE API                             │
│  simple_salesforce wrapper                  │
│  Per-user OAuth → SF REST API               │
└─────────────────────────────────────────────┘
```

## Tech Stack

- **Runtime**: FastAPI + uvicorn
- **Database**: PostgreSQL (users, sessions, messages, guardrails)
- **LLM**: OpenRouter (Claude Sonnet / Gemini Flash)
- **Salesforce**: simple_salesforce
- **WhatsApp**: Twilio API
- **Process Manager**: PM2
- **Reverse Proxy**: Nginx

## Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Salesforce Connected App (OAuth credentials)
- Twilio account (WhatsApp Sandbox)
- OpenRouter API key

### Installation

```bash
# Clone repository
git clone https://github.com/ehasanalibd-dot/sf-sidekick.git
cd sf-sidekick

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your credentials
```

### Environment Variables

```env
# Database
DATABASE_URL=postgresql://postgres:password@localhost:5432/sf_sidekick

# Salesforce OAuth
SF_CLIENT_ID=your_salesforce_consumer_key
SF_CLIENT_SECRET=your_salesforce_consumer_secret
SF_CALLBACK_URL=https://yourdomain.com/auth/salesforce/callback

# OpenRouter
OPENROUTER_API_KEY=your_openrouter_key

# Twilio WhatsApp
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_WHATSAPP_NUMBER=+14155238886

# WhatsApp Webhook
WHATSAPP_VERIFY_TOKEN=your_custom_verify_token

# App
APP_SECRET_KEY=generate_random_secret
APP_PORT=5001
```

### Database Setup

```bash
# Create database
sudo -u postgres createdb sf_sidekick

# Initialize tables
python init_db.py
```

### Salesforce Connected App Setup

1. Go to Salesforce Setup → App Manager → New Connected App
2. Enable OAuth Settings
3. Set Callback URL to your deployed domain + `/auth/salesforce/callback`
4. Selected OAuth Scopes:
   - Full access (full)
   - Perform requests at any time (refresh_token, offline_access)
5. Save and note Consumer Key/Secret

### Running Locally

```bash
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 5001 --reload
```

Visit:
- API: http://localhost:5001
- Docs: http://localhost:5001/docs
- Config: http://localhost:5001/config

## Deployment

### Production Setup with PM2 + Nginx

```bash
# Start with PM2
pm2 start venv/bin/uvicorn --name sf-sidekick -- \
  app.main:app --host 127.0.0.1 --port 5001

# Save PM2 config
pm2 save
pm2 startup

# Nginx config (see nginx/ directory)
sudo cp nginx/sfsidekick.conf /etc/nginx/sites-available/
sudo ln -s /etc/nginx/sites-available/sfsidekick.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### Nginx Configuration

```nginx
server {
    listen 80;
    server_name sfsidekick.com;
    
    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### SSL with Let's Encrypt

```bash
sudo certbot --nginx -d sfsidekick.com
```

## WhatsApp Setup

1. Go to Twilio Console → Programmable Messaging → Try it out → WhatsApp Sandbox
2. Set webhook URL: `https://yourdomain.com/webhook`
3. Note your Twilio phone number and sandbox join code
4. Test by messaging your Twilio number

## Usage Flow

1. **Connect Salesforce**: Visit `/auth/salesforce` to OAuth login
2. **Configure**: Visit `/config` to set tone, response length, allowed objects
3. **Chat**: Message your WhatsApp number with Salesforce queries

### Example Conversations

**User**: "Show me my open opportunities"

**Assistant**: "Here are your open opportunities: [list with stage, amount, close date]"

**User**: "Log a call with John Smith from Acme Corp"

**Assistant**: "I've logged a call activity with John Smith. Is there anything else?"

**User**: "Update the Acme deal stage to Negotiation"

**Assistant**: "Updated opportunity 'Acme Corp - Enterprise License' to Negotiation stage."

## API Endpoints

- `GET /` - Health check
- `GET /docs` - Interactive API documentation
- `GET /auth/salesforce` - Initiate OAuth flow
- `GET /auth/salesforce/callback` - OAuth callback handler
- `POST /webhook` - WhatsApp webhook receiver
- `GET /config` - User configuration page
- `POST /api/config` - Update user config

## Security Model

### Layer 1: System Prompt
Instruction to stay on Salesforce topics (easily bypassed)

### Layer 2: Tool Whitelist (Primary)
LLM only exposed to 8 SF tools - no web search, terminal, file access

### Layer 3: Guardrails Middleware
- Input classifier (topic validation)
- SOQL sandbox (no DDL, no SELECT *, object allowlist)
- Output validator (tool call validation)

### Layer 4: Salesforce Row-Level Security
Each request uses user's OAuth token - Salesforce enforces org sharing rules

## MVP Scope (2 weeks)

✅ Users table + SF OAuth login  
✅ FastAPI agent service  
✅ 8 core SF tools  
✅ Guardrails (input + output validation)  
✅ WhatsApp delivery (Twilio Sandbox)  
✅ Basic config page  
✅ Conversation memory (PostgreSQL)  
⬜ Daily pipeline reminder cron (TODO)  
⬜ Telegram adapter (Phase 2)  
⬜ MS Teams adapter (Phase 3)  

## Roadmap

- **Week 1-2**: MVP - WhatsApp, 8 tools, basic config
- **Week 3-4**: Hardening - Telegram, Langfuse, red-team audit
- **Week 5-8**: Scale - Kubernetes, bulk onboarding, Teams
- **Week 9-12**: Platform - Admin dashboard, templates, voice I/O

## Contributing

This is a private project for Allianz internal use. Contact the owner for access.

## License

Proprietary - All rights reserved

## Support

For issues or questions, contact: ehasanalibd@gmail.com

---

**Built with FastAPI, PostgreSQL, and Claude AI**
