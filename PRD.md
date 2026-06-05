# SF Sidekick — Product Requirements Document
**Multi-Tenant Salesforce-Scoped Agent Platform**

Version: 0.1-draft
Date: 2026-06-04
Owner: Ehasan Ali

---

## 1. Overview

**SF Sidekick** is a multi-tenant AI agent platform that gives each Salesforce user a personalized, tightly-scoped CRM assistant delivered via WhatsApp, Telegram, or MS Teams. The agent can only operate on Salesforce data the user is authorized to see.

### Problem
Sales reps waste time toggling through Salesforce UI to log activities, update opportunities, pull pipeline views, and search contacts. Existing AI assistants (generic chatbots, Copilot) are either too broad, hallucinate actions outside CRM, or cannot enforce per-user Salesforce row-level security at scale.

### Solution
A dedicated agent per user that:
- Is **locked** to Salesforce tasks only (no web search, no code exec, no file I/O)
- Uses the **user's own SF OAuth token** so Salesforce enforces data visibility
- Is configurable in tone, verbosity, and allowed actions — but locked in capability
- Runs on a **shared runtime** (not 4,000 Hermes instances)

---

## 2. Goals

1. Serve 4,000 concurrent Salesforce users on a horizontally-scalable shared runtime
2. Enforce Salesforce-only scope across 4 defensive layers (see §6)
3. Deliver responses via WhatsApp, Telegram, and MS Teams
4. MVP in 2 weeks scoped to top-20 sales reps, then scale
5. Per-user configuration without per-user infrastructure

## 3. Non-Goals

- General-purpose AI assistant (no web search, no code execution, no browsing)
- Salesforce admin/configuration tool (we assume SF admins manage SF itself)
- Replacing Salesforce UI for complex flows (Lightning app builder, Flow, etc.)
- Multi-cloud (ServiceNow, HubSpot) at launch
- Custom tool authoring by end users

---

## 4. Users & Personas

| Persona | Needs |
|---|---|
| **Sales Rep** (primary) | Log activities in 1 message, check pipeline, search contacts, get reminders |
| **Sales Manager** | Team pipeline summaries, forecast assists |
| **Platform Admin** | Onboard users, configure templates, monitor guardrails |
| **SF Admin** | Review tool surface, audit guardrail violations |

---

## 5. Architecture (High-Level)

```
┌─────────────────────────────────────────────┐
│  AVA CONTROL PLANE                          │
│  users[], templates[], guardrails, cron     │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  SHARED AGENT RUNTIME (FastAPI)             │
│  N worker pods, autoscale                   │
│  Per-request: load user config + SF token   │
│  Shared LLM, shared tool schemas            │
└──────────────────┬──────────────────────────┘
                   ▼
┌─────────────────────────────────────────────┐
│  SF CONNECTIVITY LAYER                      │
│  simple_salesforce wrapper                  │
│  Per-user OAuth → SF REST API               │
│  SF enforces row-level security             │
└─────────────────────────────────────────────┘
```

**Decision:** Build as a FastAPI service rather than forking Hermes.
- Hermes's agent loop (~500 LOC stripped) is the reference
- enabled_toolsets pattern copied directly as Layer-2 enforcement
- Multi-tenancy, SF auth routing, and admin UI don't exist in Hermes

---

## 6. Scoping Model — 4 Defensive Layers

### Layer 1 — System Prompt (softest)
> "You are {{user.name}}'s Salesforce assistant. You ONLY help with Salesforce CRM tasks..."

Easily jailbroken. Never relied on alone.

### Layer 2 — Tool Whitelist (primary enforcement)
LLM is only exposed these tools:
- `sf_query` (SOQL — with object allowlist enforcement)
- `sf_create`, `sf_update`, `sf_upsert`
- `sf_search_contacts`, `sf_list_opportunities`
- `sf_log_activity`
- `sf_describe_object`

**No** web search, terminal, file I/O, code exec, or browser. The model literally cannot do what it has no tools for.

### Layer 3 — Guardrails Middleware
- **Input classifier**: topic must be salesforce-related, else polite refusal
- **Output validator**: every tool call validated before execution
- **Object allowlist**: per-user config restricts which SF objects they can touch (e.g., Opportunity + Contact but not User, Email, ChatterPost)
- **SOQL rewrite**: no arbitrary Apex, no `SELECT *`, enforce object allowlist

### Layer 4 — Salesforce Row-Level Security (the guarantee)
Each request runs with the user's own OAuth token. Salesforce enforces org sharing rules. This is the hard security boundary — even a fully compromised agent cannot see data the user wouldn't see in SF UI.

---

## 7. Features

### 7.1 User-Configurable (in-app settings)

| Setting | Options | Default |
|---|---|---|
| Display name | free text | "{{firstName}}'s SF Helper" |
| Tone | casual / professional / formal | professional |
| Response length | brief / balanced / detailed | balanced |
| Default SF objects | multi-select of allowed objects | Opportunity, Contact |
| Allowed actions | read / create / update (delete always off) | read + update |
| Reminder schedule | daily/weekly pipeline nudge, custom | daily 09:00 |
| Voice enabled | on / off | off |

### 7.2 Platform-Controlled (locked)

- LLM model choice (Gemini or Claude via OpenRouter)
- Tool list (no user additions)
- SF OAuth (enforced via login flow)
- Guardrail thresholds
- Delivery channel list

### 7.3 Admin-Only

- User onboarding (bulk CSV or SSO SCIM)
- Template authoring (pre-configured agent packages: "AE", "SDR", "Manager")
- Guardrail violation dashboard
- Model/cost budget per tenant

---

## 8. MVP Scope (2 weeks, top-20 reps)

### In Scope
- [ ] Users table + SF OAuth login flow (Salesforce Connected App)
- [ ] FastAPI agent service with per-request user context loading
- [ ] 8 core SF tools: `sf_query`, `sf_create`, `sf_update`, `sf_search_contacts`, `sf_list_opportunities`, `sf_log_activity`, `sf_describe_object`, `sf_get_record`
- [ ] Guardrails: input classifier + SOQL object allowlist + output validator
- [ ] WhatsApp delivery (Twilio Sandbox → production later)
- [ ] Basic config page (name, tone, response length, object allowlist)
- [ ] Memory: per-user conversation history (PostgreSQL, 30-day retention)
- [ ] Daily pipeline-reminder cron

### Out of Scope for MVP
- Telegram + Teams (delivery adapters added in phase 2)
- Voice I/O
- File attachments
- Multi-language
- Admin dashboard (use DB queries + Grafana)
- Bulk actions

### Success Criteria (for top-20 pilot)
- 80% of reps use it daily for ≥3 interactions
- 0 guardrail-bypass incidents (verified by audit log)
- P95 response latency < 4s
- Rep-reported time savings ≥ 20 min/day

---

## 9. Technical Requirements

| Area | Choice | Rationale |
|---|---|---|
| Runtime | FastAPI + uvicorn | Fast, async, easy per-request context |
| LLM | OpenRouter (Claude Sonnet / Gemini Flash) | Flexibility, cost control |
| DB | PostgreSQL | Users, sessions, memory, cron, guardrail audit |
| Cache | Redis | Rate limits, conversation context hot-path |
| SF SDK | simple_salesforce | Mature, well-typed |
| Auth | Salesforce OAuth 2.0 Web Flow | Per-user token, refresh supported |
| Queue | BullMQ (Redis) | Reminders, async tool execution |
| Observability | Langfuse | LLM cost, latency, trace per user |
| Hosting | Kubernetes (or single VPS for MVP) | Horizontal scaling path |

### Data Model (core)
```
users { id, sf_org_id, sf_access_token, sf_refresh_token, config:jsonb, created_at }
sessions { id, user_id, channel, started_at }
messages { id, session_id, role, content, tool_calls:jsonb, latency_ms }
guardrail_events { id, user_id, layer, action, blocked:bool, reason }
crons { id, user_id, schedule, template_id, next_run }
templates { id, name, system_prompt, tool_allowlist, object_allowlist:jsonb }
```

---

## 10. Security Model

- **SF OAuth tokens** encrypted at rest (Postgres `pgcrypto` or Vault)
- **Per-request context isolation**: each LLM call loads only the requesting user's config + token
- **Tool-call audit log**: every tool invocation recorded with user, tool, params, result hash
- **Input classifier**: heuristic + small local classifier, fallback to refusal on low confidence
- **SOQL sandbox**: deny DDL, deny Apex, enforce object allowlist at rewrite layer
- **Rate limits**: per-user (60 req/10min), per-tenant (5K req/hr)
- **Delivery-channel auth**: WhatsApp Business verified, Telegram bot token guarded, Teams app registration

---

## 11. Delivery Channels

**Phase 1 (MVP):** WhatsApp via Twilio (reuse voice-outreach-demo pattern)
**Phase 2:** Telegram Bot API (native, cheap)
**Phase 3:** MS Teams via Graph API + bot registration

All channels abstract behind a `DeliveryAdapter` interface:
```python
class DeliveryAdapter(Protocol):
    async def send(self, user_id: str, content: str, media: bytes | None) -> None: ...
    async def receive(self) -> AsyncIterator[InboundMessage]: ...
```

---

## 12. Reference Repos (study, don't fork)

| Repo | Why |
|---|---|
| [kktae/salesforce-agent](https://github.com/kktae/salesforce-agent) | 40+ SF tool definitions — extract the top 10 we need |
| [smn2gnt/MCP-Salesforce](https://github.com/smn2gnt/MCP-Salesforce) | SF auth + simple_salesforce bridge patterns |
| [NeusaM21/smart-whatsapp-ai-crm](https://github.com/NeusaM21/smart-whatsapp-ai-crm) | WhatsApp + FastAPI delivery plumbing |

---

## 13. Success Metrics (post-MVP, 4K users)

- Agent handles ≥ 30% of rep-initiated SF actions without manual fallback
- Avg session response latency P95 < 3s at 500 concurrent users
- Monthly SF API cost per user < $2 (we absorb LLM cost)
- < 0.1% guardrail-bypass false-negative rate (verified by red-team drills)
- NPS ≥ 45 among pilot cohort

---

## 14. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| LLM hallucinating a tool call we don't have | Layer 2: tool schema is the ground truth; unknown calls rejected |
| SOQL injection via user prompt | Layer 3: parameterized queries + object allowlist + no Apex |
| OAuth token leak | Encrypt at rest, short-lived access (15 min) with rotation |
| Cost blow-up at 4K users | Per-user daily token budget, caching of frequent queries, cheaper model tier for classification |
| Prompt-injection over WhatsApp | Input classifier + output validator + refusal logging |
| Multi-tenant cross-contamination | Per-request context loading, never cached across users |
| SF API rate limits | Exponential backoff + tenant-aware request queueing |

---

## 15. Open Questions

1. **SSO provider** — Entra ID (Allianz pattern) or pure Salesforce OAuth?
2. **Voice** — ElevenLabs TTS on reminders, or text-only MVP?
3. **Billing** — free with usage caps, or per-seat enterprise pricing?
4. **On-prem option** — needed for enterprise contracts (banking, health)?
5. **Langfuse vs in-house** — LLM observability?

---

## 16. Roadmap

- **Week 1–2:** MVP — top-20 reps on WhatsApp, 8 tools, basic config, cron
- **Week 3–4:** Hardening — Telegram adapter, Langfuse, red-team audit
- **Week 5–8:** Scale — Kubernetes migration, bulk onboarding, Teams adapter
- **Week 9–12:** Platform — admin dashboard, templates marketplace, voice I/O
