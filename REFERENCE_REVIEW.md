# Reference Repo Deep Review

**Date:** 2026-06-04
**Reviewer:** Hermes Agent
**Scope:** Extract reusable patterns for SF Sidekick MVP from 3 reference repos

---

## Executive Summary

| Repo | Primary Value | Reusable | Study-Only |
|------|---------------|----------|------------|
| **kktae/salesforce-agent** | 35+ SF tool definitions, ADK integration | Tool schemas, object allowlist pattern | Google ADK auth complexity |
| **smn2gnt/MCP-Salesforce** | MCP tool definitions, simple_salesforce + auth patterns | Core CRUD ops, MCP tool design | OAuth flow (no refresh logic) |
| **NeusaM21/smart-whatsapp-ai-crm** | WhatsApp webhook + FastAPI CRUD | Pydantic schemas, route structure | Gemini integration (too simple) |

**Bottom line:** Extract tool schemas from all 3, skip their auth (we'll build OAuth 2.0 web flow with refresh), and use WhatsApp schema + route pattern as-is.

---

## Repo 1: kktae/salesforce-agent

### What It Is
Google ADK (Agent Development Kit) + Salesforce toolset with 35+ tools. Uses `AuthenticatedFunctionTool` for OAuth or platform-injected tokens (Agentspace mode).

### Key Files Reviewed
- `toolset.py` — 35 tool definitions, all async, credential injection pattern
- `operations.py` — thin wrappers around `simple_salesforce` methods
- `auth.py` — ADK auth config, env-var-based SF client init
- `agent.py` — ADK agent assembly

### ✅ Reusable (Direct Copy or Adapt)

#### 1. Tool Whitelist Pattern (from `toolset.py:71-118`)
```python
tools = [
    # Query tools
    make_tool(self.salesforce_query),
    make_tool(self.salesforce_query_all),
    make_tool(self.salesforce_query_more),
    make_tool(self.salesforce_search),
    # Record CRUD tools
    make_tool(self.salesforce_get_record),
    make_tool(self.salesforce_create_record),
    make_tool(self.salesforce_update_record),
    make_tool(self.salesforce_delete_record),
    make_tool(self.salesforce_upsert_record),
    # Metadata tools
    make_tool(self.salesforce_describe_object),
    make_tool(self.salesforce_list_objects),
    make_tool(self.salesforce_get_object_fields),
    # Currency tools
    make_tool(self.salesforce_get_currency_config),
    # DateTime tools (no auth required)
    FunctionTool(func=self.get_current_datetime),
    # Identity tools
    make_tool(self.salesforce_get_user_identity),
    # Report tools (5 tools)
    make_tool(self.salesforce_list_reports),
    make_tool(self.salesforce_run_report),
    # ...
    # Dashboard tools (5 tools)
    # File & Content tools (2 tools)
    # Approval tools (4 tools)
    # Bulk API tools (4 tools)
]
```
**Why reuse:** Shows exactly which 35 tools exist. For MVP, extract only the top 8:
- `salesforce_query` (SOQL)
- `salesforce_get_record`
- `salesforce_create_record`
- `salesforce_update_record`
- `salesforce_describe_object`
- `salesforce_list_objects`
- `salesforce_search` (SOSL)
- ~~`salesforce_delete_record`~~ (keep off by default, enable in config if needed)

#### 2. Tool Schema Pattern (from `toolset.py:211-232`)
```python
async def salesforce_query(
    self,
    soql: str,
    include_deleted: bool = False,
    *,
    tool_context: ToolContext,
    credential: AuthCredential | None = None,
) -> dict[str, Any]:
    """Execute a SOQL query against Salesforce.

    Args:
        soql: SOQL query string (e.g., "SELECT Id, Name FROM Account LIMIT 200")
        include_deleted: If True, includes deleted and archived records

    Returns:
        Query results containing totalSize, done, records, and nextRecordsUrl
    """
    client = await self._get_client(tool_context, credential)
    if error := self._check_auth(client):
        return error
    ops = SalesforceOperations(cast(Salesforce, client))
    return ops.query(soql, include_deleted=include_deleted)
```
**Why reuse:** Google-style docstrings with examples → these get sent to the LLM as tool descriptions. The `include_deleted` flag is a good pattern (we'll skip it for MVP).

**Adaptation needed:** Remove `tool_context` and `credential` params (we'll inject `Salesforce` client via FastAPI dependency, not ADK).

#### 3. Object Allowlist Guard (implied pattern)
The `tool_filter` predicate in `toolset.py:39-45`:
```python
def __init__(self, tool_filter: ToolPredicate | None = None):
    super().__init__(tool_filter=tool_filter)
    self._tool_filter = tool_filter
```
**Why reuse:** This is the Layer 2 enforcement pattern. We'll implement our own filter that:
- Loads `user.config.object_allowlist` from DB
- Rejects tool calls where `sobject not in allowlist`
- Logs violations to `guardrail_events` table

#### 4. Upsert Pattern (from `toolset.py:419-442`)
```python
async def salesforce_upsert_record(
    self,
    sobject: str,
    external_id_field: str,
    data: dict[str, Any],
    # ...
) -> dict[str, Any]:
```
**Why reuse:** Upsert is critical for sync scenarios (e.g., "update contact if exists, create if not"). Keep in MVP.

#### 5. Error Handling Pattern (from `toolset.py:196-207`)
```python
def _check_auth(self, client: Union[Salesforce, dict]) -> dict | None:
    """Check if client is valid, return error response if not."""
    if isinstance(client, dict):
        return client  # It's an error dict
    return None
```
**Why reuse:** Tools return `dict` on error, not raise exceptions. This lets the LLM see structured errors and retry. Simple, effective.

### ⚠️ Study-Only (Don't Copy)

#### 1. Google ADK Auth Complexity (from `auth.py`, `toolset.py:125-194`)
```python
# Agentspace mode: platform-injected token
if AGENTSPACE_MODE:
    access_token = tool_context.state.get(SALESFORCE_AUTH_ID)
    # ...
# Local/dev mode: credential injected by AuthenticatedFunctionTool
else:
    access_token = credential.oauth2.access_token
```
**Why study-only:** ADK's `AuthenticatedFunctionTool` handles OAuth flow + refresh automatically. We're not using ADK — we'll build our own OAuth 2.0 web flow with refresh token stored in PostgreSQL. This repo's auth is ADK-specific.

**What to learn:** The pattern of checking `instance_url` separately from `access_token` (SF returns both in OAuth response, but `simple_salesforce` needs them as separate params).

#### 2. Bulk API Tools (from `toolset.py:113-118`)
```python
make_tool(self.salesforce_bulk_query),
make_tool(self.salesforce_bulk_insert),
make_tool(self.salesforce_bulk_update),
make_tool(self.salesforce_bulk_delete),
```
**Why study-only:** Bulk API is async (you submit a job, poll for results). For MVP (top-20 reps), single-record CRUD is fine. Add bulk ops in Phase 2 for batch imports.

#### 3. Report & Dashboard Tools (from `toolset.py:94-104`)
```python
make_tool(self.salesforce_list_reports),
make_tool(self.salesforce_run_report),
make_tool(self.salesforce_describe_report),
make_tool(self.salesforce_run_report_async),
make_tool(self.salesforce_get_report_instance),
# ...
make_tool(self.salesforce_list_dashboards),
make_tool(self.salesforce_get_dashboard_results),
```
**Why study-only:** Reports are complex (you need to parse report metadata, handle async execution). For MVP, reps just need SOQL queries. Add reports in Phase 2.

#### 4. Approval Tools (from `toolset.py:109-112`)
```python
make_tool(self.salesforce_get_approval_history),
make_tool(self.salesforce_submit_approval),
make_tool(self.salesforce_approve_reject),
make_tool(self.salesforce_get_pending_approvals),
```
**Why study-only:** Approvals are a separate SF workflow engine. Out of scope for sales rep assistant.

### 🚨 Pitfalls to Avoid

1. **No SOQL validation** — `salesforce_query` accepts any string and passes directly to `simple_salesforce.query()`. No check for `SELECT *`, no object allowlist enforcement, no DDL prevention. **We must add a SOQL rewrite/sandbox step before execution.**

2. **No rate limiting** — No per-user or per-tenant request throttling. At 4K users, this will hit SF API limits (100K calls/24hr for Enterprise edition). **We need Redis-based rate limiting per user.**

3. **ADK coupling** — The entire toolset is tightly coupled to ADK's `ToolContext` and `AuthenticatedFunctionTool`. Extracting the tool schemas is easy, but the auth plumbing is ADK-specific.

---

## Repo 2: smn2gnt/MCP-Salesforce

### What It Is
MCP (Model Context Protocol) server for Salesforce. 16 tools exposed as MCP tools. Uses `simple_salesforce` for all SF operations. Auth via environment variables (no OAuth refresh).

### Key Files Reviewed
- `server.py` — all tool definitions, MCP server setup, simple_salesforce init
- `README.md` — auth methods, tool list

### ✅ Reusable (Direct Copy or Adapt)

#### 1. Core CRUD Tool Definitions (from `server.py:150-300`)
```python
# Example: create_record
server.tool(
    "create_record",
    "Create a new record in Salesforce",
    {
        "object_name": {"type": "string", "description": "SObject type name"},
        "data": {"type": "object", "description": "Field name-value pairs"},
        "_required": ["object_name", "data"]
    }
)
async def create_record(arguments: dict[str, str]) -> list[types.TextContent]:
    object_name = arguments.get("object_name")
    data = arguments.get("data")
    if not object_name or not data:
        raise ValueError("Missing 'object_name' or 'data' argument")
    sf_object = getattr(sf.sf, object_name)
    results = sf_object.create(data)
    return [types.TextContent(type="text", text=json.dumps(results, indent=2))]
```
**Why reuse:** Clean, minimal tool definitions. MCP uses Pydantic schemas, but the pattern is: validate inputs → call `simple_salesforce` → format output as text. We'll adapt this to OpenAI function calling format.

#### 2. Record Formatting (from `server.py:120-148`)
```python
def format_records(records: list[dict], format: str = "csv") -> str:
    """Format records as CSV, Markdown, or JSON"""
    if not records:
        return "No records found."
    
    if format == "json":
        return json.dumps(records, indent=2)
    
    # For CSV/Markdown, flatten nested fields
    flat_records = []
    for record in records:
        flat = {}
        for key, value in record.items():
            if key == "attributes":
                continue
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    flat[f"{key}.{sub_key}"] = sub_value
            else:
                flat[key] = value
        flat_records.append(flat)
    
    if format == "markdown":
        # ... markdown table formatting
    else:
        # ... CSV formatting
```
**Why reuse:** Multi-format output (CSV/Markdown/JSON) is useful. LLM can ask for Markdown for human-readable, JSON for structured data. We'll keep this.

#### 3. Error Handling Pattern (from `server.py:668-698`)
```python
elif name == "update_record":
    # ...
    sf_object = getattr(sf_client.sf, object_name)
    results = sf_object.update(record_id, data)
    return [
        types.TextContent(
            type="text",
            text=f"Update {object_name} Record Result: {results}",
        )
    ]
```
**Why reuse:** Returns structured result (status code 204 = success). LLM can check if update succeeded or failed.

#### 4. Bulk Operations Pattern (from `server.py:779-848`)
```python
elif name == "bulk_update_records":
    # ...
    for record in records_data:
        if not isinstance(record, dict) or 'Id' not in record:
            raise ValueError("Each record in 'data' must be an object and include an 'Id' field for bulk updates.")
    
    bulk_op = getattr(sf_client.sf.bulk, object_name)
    results = bulk_op.update(records_data)
```
**Why reuse:** Validation before bulk op (check each record has `Id`). Good defensive pattern. We'll skip bulk ops for MVP but keep this for Phase 2.

### ⚠️ Study-Only (Don't Copy)

#### 1. Auth via Environment Variables (from `server.py:30-60`, `README.md:66-78`)
```python
# Auth methods supported:
# 1. OAuth: SALESFORCE_ACCESS_TOKEN + SALESFORCE_INSTANCE_URL
# 2. Client Credentials: SALESFORCE_CLIENT_ID + SALESFORCE_CLIENT_SECRET
# 3. Salesforce CLI: sf org display --json
# 4. Username/Password: SALESFORCE_USERNAME + SALESFORCE_PASSWORD + SALESFORCE_SECURITY_TOKEN
```
**Why study-only:** No OAuth refresh token logic. If `SALESFORCE_ACCESS_TOKEN` expires (15 min for SF access tokens), the server fails. For 4K users, we need:
- Per-user refresh tokens stored encrypted in DB
- Auto-refresh on token expiry (or preemptive refresh 5 min before expiry)
- Fallback to re-auth flow if refresh fails

**What to learn:** The 4 auth methods are useful for dev/test. We'll support:
- OAuth 2.0 web flow (production)
- Username/password (dev/test only, with security token)

#### 2. MCP Server Setup (from `server.py:853-869`)
```python
async def run():
    async with mcp.server.stdio.stdio_server() as (read, write):
        await server.run(
            read,
            write,
            InitializationOptions(
                server_name="salesforce-mcp",
                server_version="0.2.0",
                # ...
            ),
        )
```
**Why study-only:** MCP is a protocol for exposing tools to LLMs (used by Claude Desktop, etc.). We're not building an MCP server — we're building a FastAPI service that calls an LLM. Skip this.

#### 3. Tooling/Apex Execute (from `server.py:714-748`)
```python
elif name == "tooling_execute":
    results = sf_client.sf.toolingexecute(action, method=method, data=data)
elif name == "apex_execute":
    results = sf_client.sf.apexecute(action, method=method, data=data)
```
**Why study-only:** Tooling API and Apex REST are for SF admins/developers, not sales reps. Dangerous to expose (can run arbitrary Apex code). **Do not include in MVP.**

---

## Repo 3: NeusaM21/smart-whatsapp-ai-crm

### What It Is
FastAPI + WhatsApp Cloud API + Gemini AI + PostgreSQL CRM. Simple sales assistant that qualifies leads via WhatsApp.

### Key Files Reviewed
- `app/routes/whatsapp.py` — webhook verification + message handling
- `app/schemas/whatsapp.py` — Pydantic models for WhatsApp webhook payload
- `app/services/ai_service.py` — Gemini integration (very simple)
- `app/core/config.py` — pydantic-settings for env vars
- `app/main.py` — FastAPI app setup

### ✅ Reusable (Direct Copy or Adapt)

#### 1. WhatsApp Webhook Verification (from `whatsapp.py:17-44`)
```python
@router.get("/webhook", summary="Verify Webhook")
async def verify_webhook(request: Request):
    """
    Verifica o token do Webhook para a Meta/WhatsApp.
    """
    VERIFY_TOKEN = settings.VERIFY_TOKEN

    try:
        mode = request.query_params.get("hub.mode")
        token = request.query_params.get("hub.verify_token")
        challenge = request.query_params.get("hub.challenge")

        if mode == "subscribe" and token == VERIFY_TOKEN:
            print("INFO: Webhook verificado com sucesso!")
            return challenge
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Token de verificação inválido"
            )
    except Exception as e:
        # ...
```
**Why reuse:** Standard WhatsApp Cloud API webhook verification (Meta sends `hub.mode`, `hub.verify_token`, `hub.challenge`). We'll use this as-is for SF Sidekick's WhatsApp delivery.

**Adaptation needed:** Add logging (use `structlog` or `logging` module, not `print()`).

#### 2. WhatsApp Webhook Payload Schema (from `schemas/whatsapp.py`)
```python
class WhatsAppMessageContent(BaseModel):
    """Define a estrutura do campo 'text' da mensagem."""
    body: str

class WhatsAppMessageData(BaseModel):
    """Define a estrutura básica de uma mensagem de entrada."""
    from_field: str = Field(alias="from")  # 'from' is a Python reserved word
    text: WhatsAppMessageContent

class WhatsAppChangeValue(BaseModel):
    """Define a estrutura do campo 'value' dentro de 'changes'."""
    messages: List[WhatsAppMessageData] = []
    
class WhatsAppChange(BaseModel):
    """Define a estrutura do campo 'changes'."""
    value: WhatsAppChangeValue

class WhatsAppEntry(BaseModel):
    """Define a estrutura do campo 'entry'."""
    changes: List[WhatsAppChange] = Field(min_items=1)

class WhatsAppWebhookIn(BaseModel):
    """Schema que representa o payload completo do webhook do WhatsApp."""
    object: str
    entry: List[WhatsAppEntry] = Field(min_items=1)
```
**Why reuse:** Complete Pydantic validation for WhatsApp webhook payloads. Handles the nested structure:
```
webhook → entry[] → changes[] → value → messages[] → {from, text.body}
```
We'll copy this as-is.

#### 3. Message Handling Pattern (from `whatsapp.py:48-112`)
```python
@router.post("/webhook", summary="Receive Message")
async def receive_message(payload: WhatsAppWebhookIn):
    # 1. Extract message
    try:
        message_data = payload.entry[0].changes[0].value.messages[0]
        message_text = message_data.text.body
        from_number = message_data.from_field
    except (IndexError, AttributeError):
        return {"status": "ok", "message": "Evento ignorado (status/notificação ou formato de mensagem não suportado)."}

    # 2. Call AI
    ai_response = await run_in_threadpool(get_ai_response, message_text)

    # 3. CRM logic (upsert lead in DB)
    async with SessionLocal() as db:
        result = await db.execute(select(Lead).where(Lead.phone == from_number))
        lead = result.scalar_one_or_none()

        if lead is None:
            new_lead = Lead(
                name=f"Lead {from_number}",
                phone=from_number,
                message_history=f"Cliente: {message_text}\nIA: {ai_response}",
                status="new"
            )
            db.add(new_lead)
        else:
            lead.message_history += f"\nCliente: {message_text}\nIA: {ai_response}"

        await db.commit()

    return {"status": "ok", "ai_response": ai_response, "lead_phone": from_number}
```
**Why reuse:** Clean pattern:
1. Extract message from webhook payload
2. Call AI (in threadpool to avoid blocking)
3. Upsert conversation history in DB
4. Return response (WhatsApp Cloud API doesn't need a response body — you send replies via Graph API)

**Adaptation needed:**
- Replace `get_ai_response` with our agent call (LLM + SF tools)
- Replace `Lead` model with our `Session` + `Message` models
- Add outbound message sending via WhatsApp Graph API (this repo doesn't show that)

#### 4. Pydantic Settings Pattern (from `config.py`)
```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_default=True
    )
    DATABASE_URL: str
    GEMINI_API_KEY: str
    PROJECT_NAME: str = "Smart WhatsApp AI CRM"

@lru_cache()
def get_settings():
    return Settings()

settings = get_settings()
```
**Why reuse:** Standard pydantic-settings pattern with `.env` file loading and singleton via `@lru_cache()`. We'll use the same pattern for SF Sidekick (add more env vars for SF OAuth, OpenRouter, etc.).

### ⚠️ Study-Only (Don't Copy)

#### 1. Gemini AI Service (from `ai_service.py`)
```python
client = genai.Client(api_key=settings.GEMINI_API_KEY)

SYSTEM_PROMPT = (
    "Você é um assistente de vendas e atendimento cordial e profissional "
    "para o negócio 'Smart WhatsApp CRM'. Sua missão é qualificar o lead "
    "e agendar um serviço. Responda brevemente, mantendo a conversa "
    "focada em obter o nome completo e o serviço de interesse."
)

def get_ai_response(user_message: str) -> str:
    full_prompt = f"{SYSTEM_PROMPT}\n\nMensagem do cliente: {user_message}"
    content = Content(role="user", parts=[Part.from_text(text=full_prompt)])
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[content]
    )
    return response.text
```
**Why study-only:** Too simple — no tool calling, no conversation history, no error handling for rate limits or API failures. We'll use our own agent loop with:
- Tool calling (SF tools)
- Conversation history (from DB)
- Retry logic with exponential backoff
- Model fallback (OpenRouter multi-provider)

#### 2. Lead Model (from `models/lead.py` — not fully reviewed but implied)
```python
class Lead(Base):
    name: str
    phone: str
    message_history: str  # Concatenated conversation
    status: str  # "new", "contacted", "qualified"
```
**Why study-only:** Storing conversation history as a single `message_history` string is fine for a simple lead-qualifier, but not for SF Sidekick. We need:
- Separate `Message` table (role, content, tool_calls, latency_ms)
- Per-message timestamps
- Ability to query history by session/user
- Structured tool call logging

### 🚨 Pitfalls to Avoid

1. **No outbound message sending** — This repo shows webhook receiving, but not sending replies via WhatsApp Graph API. You need:
   ```python
   async def send_whatsapp_message(to: str, text: str):
       async with httpx.AsyncClient() as client:
           await client.post(
               f"https://graph.facebook.com/v18.0/{PHONE_NUMBER_ID}/messages",
               headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
               json={
                   "messaging_product": "whatsapp",
                   "to": to,
                   "type": "text",
                   "text": {"body": text}
               }
           )
   ```

2. **No webhook signature verification** — Meta signs webhook payloads with `X-Hub-Signature-256` header (HMAC-SHA256). This repo doesn't verify signatures. **We must add verification to prevent webhook spoofing.**

3. **No message deduplication** — WhatsApp can send duplicate webhooks (retries). This repo doesn't check `message_data.id` to dedupe. **We need to store `message_id` and skip if already processed.**

4. **Synchronous AI call** — `run_in_threadpool(get_ai_response, message_text)` is better than blocking, but still synchronous. For SF Sidekick, we need async LLM calls (OpenRouter supports async).

---

## MVP Tool List (Final)

Based on the review, here are the 8 tools for SF Sidekick MVP:

| # | Tool Name | Source Repo | Params | Description |
|---|-----------|-------------|--------|-------------|
| 1 | `sf_query` | salesforce-agent | `soql: str` | Execute SOQL query |
| 2 | `sf_get_record` | salesforce-agent | `sobject: str, record_id: str, fields: str` | Get record by ID |
| 3 | `sf_create` | salesforce-agent | `sobject: str, data: dict` | Create record |
| 4 | `sf_update` | salesforce-agent | `sobject: str, record_id: str, data: dict` | Update record |
| 5 | `sf_describe_object` | salesforce-agent | `sobject: str` | Get object metadata |
| 6 | `sf_list_objects` | salesforce-agent | (none) | List all SObjects |
| 7 | `sf_search` | salesforce-agent | `sosl: str` | SOSL search |
| 8 | `sf_get_user_identity` | salesforce-agent | (none) | Get current user info |

**Excluded from MVP:**
- `sf_delete` (dangerous, enable in config)
- `sf_upsert` (complex, add in Phase 2)
- Bulk operations (Phase 2)
- Reports/Dashboards (Phase 2)
- Approvals (out of scope)
- Tooling/Apex (dangerous, never expose)

---

## Architecture Recommendations

### 1. FastAPI Service Structure
```
app/
├── main.py                    # FastAPI app, routers
├── core/
│   ├── config.py              # pydantic-settings
│   └── security.py            # OAuth, token encryption
├── db/
│   ├── base.py                # SQLAlchemy base
│   ├── session.py             # async session
│   └── models.py              # User, Session, Message, GuardrailEvent
├── schemas/
│   ├── whatsapp.py            # Copy from smart-whatsapp-ai-crm
│   └── telegram.py            # Telegram webhook schema
├── services/
│   ├── agent.py               # LLM + tool calling loop
│   ├── salesforce.py          # simple_salesforce wrapper + object allowlist
│   └── delivery.py            # WhatsApp/Telegram/Teams adapters
├── tools/
│   ├── __init__.py            # Tool registry
│   ├── sf_query.py            # sf_query tool
│   ├── sf_crud.py             # sf_get_record, sf_create, sf_update
│   ├── sf_metadata.py         # sf_describe_object, sf_list_objects
│   ├── sf_search.py           # sf_search (SOSL)
│   └── sf_identity.py         # sf_get_user_identity
└── routes/
    ├── whatsapp.py            # Copy webhook from smart-whatsapp-ai-crm
    └── telegram.py            # Telegram webhook
```

### 2. Per-User SF Client Injection
```python
from fastapi import Depends, Request
from simple_salesforce import Salesforce

async def get_sf_client(request: Request) -> Salesforce:
    """Dependency: inject per-user Salesforce client."""
    user = request.state.user  # Set by auth middleware
    
    # Load encrypted token from DB, decrypt
    token = await decrypt_token(user.sf_refresh_token)
    
    # Refresh if needed (access tokens expire in 15 min)
    if user.sf_token_expires_at < datetime.utcnow() + timedelta(minutes=5):
        token = await refresh_sf_token(user.sf_refresh_token)
        await update_user_token(user.id, token)
    
    # Return authenticated client
    return Salesforce(
        instance_url=user.sf_instance_url,
        session_id=token["access_token"],
        version="60.0"
    )
```

### 3. Object Allowlist Enforcement
```python
def enforce_object_allowlist(soql: str, user: User) -> str:
    """Rewrite SOQL to enforce object allowlist."""
    # Parse SOQL to extract object names
    # (use a SOQL parser or regex for MVP)
    objects = extract_objects_from_soql(soql)
    
    # Check against user's allowlist
    allowed = user.config.object_allowlist  # e.g., ["Opportunity", "Contact"]
    for obj in objects:
        if obj not in allowed:
            raise GuardrailViolation(f"Object {obj} not in allowlist")
    
    # Optional: rewrite SELECT * to explicit fields
    return soql
```

### 4. Conversation History Management
```python
async def get_conversation_history(session_id: str, limit: int = 10) -> list[Message]:
    """Load last N messages for context."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        return list(reversed(result.scalars().all()))
```

### 5. Webhook Signature Verification (for WhatsApp)
```python
import hmac
import hashlib

def verify_whatsapp_signature(payload: bytes, signature: str, app_secret: str) -> bool:
    """Verify X-Hub-Signature-256 header."""
    expected = "sha256=" + hmac.new(
        app_secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature, expected)
```

---

## Next Steps

1. **Clone patterns into SF Sidekick scaffold** — copy WhatsApp schema, webhook routes, pydantic-settings
2. **Build OAuth 2.0 web flow** — SF Connected App setup, token exchange, refresh logic
3. **Implement 8 SF tools** — adapt from salesforce-agent schemas, add object allowlist enforcement
4. **Build agent loop** — LLM call with tool calling, conversation history injection, response formatting
5. **Add guardrails middleware** — input classifier, SOQL sandbox, output validator
6. **Deploy MVP** — top-20 reps on WhatsApp, PostgreSQL, Redis, Langfuse

---

## Cost Estimate (MVP, 4K users)

| Component | Monthly Cost | Notes |
|-----------|--------------|-------|
| LLM (OpenRouter) | $800-1,200 | Claude Sonnet / Gemini Flash, ~5K msgs/user/month |
| PostgreSQL (managed) | $50-100 | 8GB RAM, 100GB storage |
| Redis (managed) | $30-50 | For rate limiting, session cache |
| Kubernetes (3 nodes) | $150-200 | Auto-scaling, 4 CPU / 8GB each |
| WhatsApp Cloud API | $0 | Free for 1K conversations/month, then $0.005/msg |
| **Total** | **$1,030-1,550** | **~$0.25-0.39 per user/month** |

**Revenue model:** Charge $5-10/user/month → 50-80% margin at scale.

---

## References

- [kktae/salesforce-agent](https://github.com/kktae/salesforce-agent) — 35+ SF tools, ADK integration
- [smn2gnt/MCP-Salesforce](https://github.com/smn2gnt/MCP-Salesforce) — MCP server, simple_salesforce
- [NeusaM21/smart-whatsapp-ai-crm](https://github.com/NeusaM21/smart-whatsapp-ai-crm) — WhatsApp + FastAPI + Gemini
- [simple_salesforce docs](https://simple-salesforce.readthedocs.io/) — Python SF SDK
- [WhatsApp Cloud API docs](https://developers.facebook.com/docs/whatsapp/cloud-api) — Webhook + Graph API
