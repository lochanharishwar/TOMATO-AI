<div align="center">

# Tomato AI

### One gateway for every model. One workspace for every AI team.

A multi-provider AI gateway and internal developer platform for building, governing and observing reliable LLM applications.

**India AI Open · AI Engineer — Scale**

[Explore the dashboard](#explore-the-dashboard) · [How it works](#system-architecture) · [Run locally](#run-locally) · [API examples](#use-the-gateway)

</div>

![Tomato AI Overview dashboard showing example request volume, latency, usage and provider distribution](docs/images/overview.jpg)

*Actual Tomato AI frontend running in its public, read-only demo workspace. The figures are illustrative records, not production traffic or measured benchmarks.*

## Why Tomato AI?

An application that calls multiple LLM providers directly has to implement authentication, failover, limits, safety, cost tracking and debugging on its own. Every team repeats that work.

Tomato AI moves those concerns into a **shared AI infrastructure layer**. Product teams integrate with one OpenAI-compatible endpoint, while platform administrators manage policies, prompts, usage and reliability from one workspace.

| Without a gateway | With Tomato AI |
| :--- | :--- |
| Different integration code for each model provider | One chat-completions API, with Gemini and Groq adapters |
| Manual retries and provider switching | Policy-based routing, bounded retries and circuit breakers |
| Difficult-to-track token spend across teams | Team API keys, RPM limits and transactional token/INR budgets |
| Repeated requests incur repeated inference | Eligible requests can reuse a team-isolated semantic cache |
| Prompt changes are hard to compare and roll out | Versioned prompts, datasets, evaluation runs and explicit promotion |
| Failures are difficult to investigate | Request-level traces, routing events and usage analytics |

## Explore the dashboard

The frontend opens directly into a **public demo workspace**. No password or provider credentials are needed to explore the sample data. The sidebar's **Access live workspace** action opens the administrator sign-in dialog only when real administration or inference is needed.

The demo is deliberately read-only. It does not create real API keys, invoke providers, change a live database or generate refunds. In live mode, administrator authentication protects management APIs and team API keys separately authenticate inference requests.

| Screen | What you can understand and do in the live workspace |
| :--- | :--- |
| [Overview](#overview) · `/` | Track requests, latency, tokens, cost, fallback rate and cache hit rate. |
| [Gateway & Teams](#gateway--teams) · `/gateway` | Configure team routing, limits, guardrails, cache and API keys. |
| [Prompts & Evals](#prompts--evals) · `/prompts` | Develop prompt versions, manage datasets, compare results and promote a version. |
| [Traces](#traces) · `/traces` | Filter requests and examine the provider, timing, accounting and routing events. |
| [Refund Agent](#refund-agent) · `/agent` | Inspect a reference tool-driven workflow, its mock orders, confirmations and traces. |
| [API Playground](#api-playground) · `/playground` | Edit JSON requests, use a team key and inspect JSON or SSE responses. |
| [Documentation](#documentation) · `/documentation` | Learn the API through examples, OpenAPI reference and developer guides. |

### Overview

A single operational view brings gateway activity together. Use the team, provider and time-range filters to narrow the analysis; use recent requests to investigate a particular trace.

### Gateway & Teams

![Gateway and Teams page with team budgets and configured Gemini and Groq providers](docs/images/gateway-teams.jpg)

The control plane creates the boundary between applications and infrastructure: configure a team, issue a scoped API key, choose a routing strategy and define its budgets and guardrails.

### Prompts & Evals

![Prompts and Evals dashboard showing the evaluation workflow](docs/images/prompts-evals.jpg)

A prompt is developed as immutable versions. A dataset supplies inputs and expected outputs. The background evaluator compares version/model combinations by score, latency and accounted cost. A human explicitly promotes the selected version.

### Traces

![Traces dashboard showing request history and trace details](docs/images/traces.jpg)

Inspect an individual request rather than guessing why it was slow, expensive or unsuccessful. Trace events connect provider attempts, caching and gateway outcomes to the original request ID.

### Refund Agent

![Refund Agent page showing the example refund conversation, selected mock order and tools](docs/images/refund-agent.jpg)

The reference agent demonstrates the platform through a customer-support use case. The model selects a tool, but server-side checks control whether the action can happen. A completed demo refund is only a simulated record.

### API Playground

<details>
<summary>View the API Playground screenshot</summary>

![API Playground showing a chat completion JSON request and illustrative response](docs/images/api-playground.jpg)

</details>

Test the same endpoint that product applications use. View response content, raw JSON or SSE data, request IDs and available Tomato response headers. The demo response is illustrative; live execution requires authentication and a valid team key.

### Documentation

<details>
<summary>View the developer documentation screenshot</summary>

![Documentation page with API request examples](docs/images/documentation.jpg)

</details>

The developer hub contains copyable examples, API reference, architecture and guides. The screenshot is a local frontend preview: OpenAPI was generated from the source, and the live backend readiness indicator is unavailable because no database or provider service was started for the capture.

## System architecture

The system has three logical layers: **clients and the dashboard**, the **FastAPI gateway/control plane**, and **infrastructure and providers**. The gateway, agent, control plane and workers currently run within the same FastAPI application lifecycle; the diagram shows logical responsibilities, not independently deployed microservices.

```mermaid
flowchart TD
    subgraph CLIENTS["Clients"]
        APP["Product applications / SDKs"]
        UI["React admin and demo dashboard"]
    end

    subgraph TOMATO["Tomato AI · FastAPI application"]
        G["Inference gateway<br/>POST /v1/chat/completions"]
        C["Control plane<br/>Teams · keys · budgets · prompts"]
        AUTH["Team authentication and limits"]
        SAFE["Prompt resolution and guardrails"]
        CACHE["Eligible cache lookup"]
        ROUTE["Model routing · retries · circuit breakers"]
        AG["Refund agent"]
        EV["Evaluation worker"]
        OBS["Async trace pipeline"]
        G --> AUTH --> SAFE --> CACHE
        CACHE -->|Miss or bypass| ROUTE
        AG --> G
        EV --> G
        C --> AG
        C --> EV
        G -.->|Trace events| OBS
    end

    subgraph INFRA["Shared infrastructure"]
        DB[("PostgreSQL + pgvector<br/>Teams · prompts · cache · usage · traces")]
        REDIS[("Redis<br/>Rate limits · circuit state · trace stream")]
    end

    subgraph PROVIDERS["Model providers"]
        GEM["Google Gemini"]
        GROQ["Groq"]
    end

    APP -->|Team API key| G
    UI -->|Administrator token| C
    UI -->|Playground and team key| G
    C --> DB
    AUTH --> DB
    AUTH --> REDIS
    CACHE --> DB
    ROUTE --> GEM
    ROUTE --> GROQ
    ROUTE -->|Usage reservation and reconciliation| DB
    ROUTE --> REDIS
    OBS --> REDIS
    OBS -->|Worker persists traces| DB

    classDef accent fill:#c83d30,color:#fff,stroke:#952c22
    class G accent
```

| Layer | Implementation | Main responsibilities |
| :--- | :--- | :--- |
| Inference gateway | [Gateway router](backend/gateway/router.py), [routing engine](backend/routing/engine.py) | OpenAI-style chat, provider adapters, SSE, tool calls, exact/automatic model selection |
| Governance | [Authentication](backend/authentication/), [budgets](backend/budgets/), [guardrails](backend/guardrails/) | Team isolation, key validation, RPM, token/INR limits, PII redaction and blocked topics |
| Cache | [Cache service](backend/cache/service.py) | Eligible request matching, embeddings, pgvector similarity, TTL and configuration compatibility |
| Control plane | [Team administration](backend/control_plane/), [prompts](backend/prompts/) | Manage teams, API keys, policies, prompt versions and datasets |
| Background work | [Evaluations](backend/evaluations/worker.py), [trace pipeline](backend/observability/pipeline.py) | Claim evaluation jobs, score results, publish events and persist traces asynchronously |
| Reference application | [Refund agent](backend/agents/refund_agent.py), [tools](backend/agents/refund_tools.py) | Model-directed tool calls, deterministic checks, mock actions and trace correlation |

## How a request flows through Tomato

A product application only needs one endpoint. The gateway makes governed decisions before any model is called.

```mermaid
flowchart TD
    A["Client sends chat completion<br/>Team API key + model + messages"]
    B["Validate team and request"]
    C["Enforce RPM and available budget"]
    D["Resolve prompt version · apply guardrails"]
    E{"Cache eligible and hit?"}
    F["Return cached JSON<br/>No new completion tokens"]
    G["Select routes by model or team policy"]
    H["Reserve estimated tokens and INR"]
    I["Provider attempt"]
    J{"Provider response?"}
    K["Bounded retry or fallback<br/>Respect circuit state"]
    L["Validate structured output if requested"]
    M["JSON response or SSE stream"]
    N["Reconcile usage and reservation"]
    O["Async trace events and analytics"]
    X["Return safe error"]

    A --> B --> C --> D --> E
    B -->|Invalid| X
    C -->|Limit exceeded| X
    D -->|Blocked topic| X
    E -->|Hit| F --> O
    E -->|Miss or bypass| G --> H --> I --> J
    H -->|Reservation denied| X
    J -->|Retryable failure before delivery| K --> G
    J -->|Success| L --> M --> N --> O
    J -->|Unrecoverable failure| X
    X -.-> O

    classDef accent fill:#c83d30,color:#fff,stroke:#952c22
    class A,M accent
```

### Key design decisions

- **Routing:** `model: "auto"` uses the team's cheapest, fastest or quality policy. An explicitly known model selects its provider configuration.
- **Resilience:** Retryable errors use bounded retries and fallback. An open circuit is skipped; cooldown permits a probe. Once partial stream content has been sent, a different provider cannot transparently resume it.
- **Budget accounting:** A transactional reservation estimates tokens and INR cost before inference. Reported usage reconciles it. Unknown usage is tracked instead of presenting an unverified exact charge.
- **Semantic cache:** The service combines exact hashes, team scope, compatible request settings, conservative normalization, embeddings, a similarity threshold and expiration. Ineligible requests bypass lookup. Cache hits avoid new completion tokens; embedding work can still be required.
- **Guardrails:** Redact phone, email, Aadhaar and PAN patterns and enforce blocked topics. JSON-schema output can receive one repair attempt; structured responses are validated before streaming.
- **Observability:** Trace persistence is decoupled from the response through a local asynchronous queue, Redis Streams and a persistence worker. The dashboard reads the resulting analytics.

## Frontend architecture and navigation flow

The React frontend is built with TypeScript, Vite, React Router, Recharts and Lucide. Routes are lazy-loaded inside a shared workspace layout.

```mermaid
flowchart TD
    OPEN["Open Tomato AI"]
    SESSION{"Administrator token in session storage?"}
    DEMO["Demo workspace<br/>Read-only sample records"]
    LIVE["Live workspace<br/>Authenticated control plane"]
    SWITCH["Access live workspace"]
    AUTH["Administrator sign-in dialog"]
    NAV["Shared layout · sidebar · trace search"]
    OVER["Overview"]
    TEAMS["Gateway & Teams"]
    PROMPTS["Prompts & Evals"]
    TRACE["Traces"]
    AGENT["Refund Agent"]
    PLAY["API Playground"]
    DOC["Documentation"]

    OPEN --> SESSION
    SESSION -->|No| DEMO
    SESSION -->|Yes| LIVE
    DEMO --> SWITCH --> AUTH
    AUTH -->|Valid credentials| LIVE
    AUTH -->|Cancel / invalid credentials| DEMO
    LIVE -->|Switch to demo / token expires| DEMO
    DEMO --> NAV
    LIVE --> NAV
    NAV --> OVER & TEAMS & PROMPTS & TRACE & AGENT & PLAY & DOC

    classDef accent fill:#c83d30,color:#fff,stroke:#952c22
    class DEMO,LIVE accent
```

The API client decides which data source to use:

```mermaid
flowchart LR
    PAGE["React page / user action"] --> API["api.ts"]
    API --> MODE{"Active administrator session?"}
    MODE -->|No · read request| DEMO["demo.ts<br/>Synthetic team and request records"]
    MODE -->|No · write or run| DIALOG["Request live workspace access"]
    MODE -->|Yes| HTTP["FastAPI management APIs"]
    DEMO --> PAGE
    HTTP --> PAGE
    PAGE -->|Playground live inference · team key| GW["Gateway /v1/chat/completions"]
    PAGE -->|Readiness and OpenAPI| PUBLIC["Public system endpoints"]
```

See [App.tsx](frontend/src/App.tsx), [Layout.tsx](frontend/src/components/Layout.tsx), [api.ts](frontend/src/lib/api.ts) and [demo.ts](frontend/src/lib/demo.ts) for the implementation. The demo sign-in screen is not a mandatory landing page. Public readiness and OpenAPI still depend on a reachable backend.

### Example developer journey

```mermaid
flowchart LR
    A["1. Explore demo"] --> B["2. Access live workspace"]
    B --> C["3. Configure team and create key"]
    C --> D["4. Test a request in Playground"]
    D --> E["5. Inspect traces and usage"]
    E --> F["6. Evaluate and promote a prompt"]
```

## Reference use case: a refund agent

The refund agent exercises the gateway rather than bypassing it. Each stage uses a model-generated tool call through the same governed endpoint. The backend validates the tool arguments against the selected order and executes deterministic application logic.

```mermaid
flowchart TD
    U["Customer asks for a refund"]
    O["get_order"]
    E["check_refund_eligibility"]
    D{"Eligible?"}
    C{"Explicit confirmation?"}
    R["issue_refund"]
    S["Mock refund stored<br/>Transactional duplicate prevention"]
    T["Verified reply + trace IDs"]
    N["Explain why refund is not allowed"]
    W["Ask for confirmation; no refund yet"]

    U --> O --> E --> D
    D -->|No| N --> T
    D -->|Yes| C
    C -->|No| W
    W -.->|Customer confirms in later turn| U
    C -->|Yes| R --> S --> T

    classDef accent fill:#c83d30,color:#fff,stroke:#952c22
    class R accent
```

Tools are scoped to the selected mock order. Invalid model tool responses can receive a bounded recovery attempt. The verified reply is derived from tool results, not an unverified model claim. The tool trace IDs make the workflow inspectable in the dashboard.

> **Important:** the reference agent uses real LLM tool calls in live mode against **mock orders and mock refund records**. It does not transfer money or connect to a payment processor.

## Prompt development lifecycle

```mermaid
flowchart LR
    P["Prompt registry"] --> V1["Version 1"]
    P --> V2["Version 2"]
    DS["Dataset<br/>Inputs + expected output"] --> EV["Evaluation job"]
    V1 --> EV
    V2 --> EV
    EV --> G["Gateway<br/>Gemini / Groq"]
    G --> R["Score · latency · recorded cost<br/>Errors and accounting uncertainty"]
    R --> H["Human review"]
    H --> PROD["Promote selected version"]
```

Evaluation cases bypass cache and record the actual provider and accounting outcome; unexpected fallback or unavailable accounting is treated as an evaluation error. Promotion changes the active version without a new application deployment.

## Technology stack

| Area | Technologies |
| :--- | :--- |
| Frontend | React, TypeScript, Vite, React Router, Recharts, Lucide |
| Backend | Python 3.11, FastAPI, Uvicorn, HTTPX |
| Providers | Gemini and Groq; Gemini embeddings |
| Data and semantic search | PostgreSQL 16, pgvector, asyncpg |
| Runtime state and event queue | Redis 7 and Redis Streams |
| API | OpenAI-compatible chat completions, SSE, OpenAPI |
| Infrastructure | Docker Compose for local dependencies, multi-stage Dockerfile, Render configuration |
| Verification | Pytest, Playwright, provider verification scripts |

## Project structure

```text
TOMATO-AI/
├── backend/
│   ├── gateway/           # Chat-completions endpoint and request schemas
│   ├── routing/           # Provider selection, fallback, circuit breakers
│   ├── providers/         # Model and embedding adapters
│   ├── authentication/    # Administrator tokens and team API keys
│   ├── budgets/           # Limits, reservations and accounting
│   ├── cache/             # Exact and semantic cache
│   ├── guardrails/        # Policy, PII and structured output
│   ├── control_plane/     # Team and gateway administration
│   ├── prompts/           # Prompt registry and version resolution
│   ├── evaluations/      # Datasets, run API and background worker
│   ├── observability/     # Trace middleware, stream and analytics
│   ├── agents/            # Refund agent, tools and policy
│   └── tests/             # Backend regression tests
├── frontend/
│   ├── src/components/    # Shared layout and controls
│   ├── src/pages/         # Seven lazy-loaded workspace routes
│   ├── src/lib/           # API client, demo data and contracts
│   └── tests/             # Browser smoke tests
├── supabase/
│   ├── migrations/       # Database schema and incremental migrations
│   └── seed.sql          # Mock order seed data
├── deployment/           # Production bootstrap and launch
├── scripts/              # Setup, provider verification and smoke checks
├── docs/images/           # Actual demo UI screenshots
├── Dockerfile
├── docker-compose.yml
└── render.yaml
```

## Run locally

### Option A · Explore the demo only

**Prerequisites:** Git, Node.js and npm.

```powershell
git clone https://github.com/lochanharishwar/TOMATO-AI.git
Set-Location TOMATO-AI\frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Explore the local sample data immediately. Without a backend, public readiness and the API schema cannot be fetched, and live actions cannot run.

### Option B · Run the complete platform

**Prerequisites:** Python 3.11, Node.js, npm, Docker Desktop, Git, and your own Gemini and Groq credentials. Commands below use Windows PowerShell.

<details open>
<summary><b>1. Install dependencies and configure the environment</b></summary>

From the repository root:

```powershell
python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
& ".\.venv\Scripts\python.exe" -m scripts.init_local_env
```

The environment helper securely prompts for provider keys and generates local credentials. Existing environment files are preserved. Refer to [the environment template](.env.example). Never commit your `.env` file.

</details>

<details open>
<summary><b>2. Start PostgreSQL and Redis; apply migrations</b></summary>

```powershell
docker compose up -d --wait

Get-ChildItem "supabase\migrations" -Filter "*.sql" |
  Sort-Object Name |
  ForEach-Object {
    docker compose cp $_.FullName "postgres:/tmp/$($_.Name)"
    docker compose exec -T postgres psql -U tomato -d tomato -v ON_ERROR_STOP=1 -f "/tmp/$($_.Name)"
    if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
  }

docker compose cp supabase/seed.sql postgres:/tmp/seed.sql
docker compose exec -T postgres psql -U tomato -d tomato -v ON_ERROR_STOP=1 -f /tmp/seed.sql
```

Verify provider availability and configure pricing before making live requests (provider checks may consume tokens):

```powershell
& ".\.venv\Scripts\python.exe" -m scripts.verify_providers
& ".\.venv\Scripts\python.exe" -m scripts.configure_pricing
```

</details>

<details open>
<summary><b>3. Start the backend and frontend</b></summary>

**Terminal 1** — repository root:

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8080
```

**Terminal 2** — repository root:

```powershell
Set-Location frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

| Service | Local URL |
| :--- | :--- |
| Dashboard | http://127.0.0.1:5173 |
| API | http://127.0.0.1:8080 |
| OpenAPI (Swagger UI) | http://127.0.0.1:8080/docs |
| Readiness | http://127.0.0.1:8080/ready |

</details>

<details open>
<summary><b>4. Access your live workspace</b></summary>

The dashboard opens in demo mode. Click **Access live workspace** at the top of the sidebar. Use the administrator password from your local environment. To copy it to your clipboard without printing it in the terminal:

```powershell
& ".\.venv\Scripts\python.exe" -c "from backend.core.config import get_settings; print(get_settings().admin_password.get_secret_value())" | Set-Clipboard
```

After authentication, go to **Gateway & Teams**, configure a team, create a team API key, and use that key in the **API Playground** or your application. The administrator password is not a team API key.

</details>

## Use the gateway

A live inference request is authenticated with a team API key.

```http
POST /v1/chat/completions
Authorization: Bearer YOUR_TEAM_KEY
Content-Type: application/json
```

```json
{
  "model": "auto",
  "messages": [
    {
      "role": "user",
      "content": "Explain semantic caching in one sentence."
    }
  ],
  "max_tokens": 128,
  "stream": false
}
```

Set `stream: true` for server-sent events. Request `stream_options: {"include_usage": true}` to receive usage when available. The gateway accepts text message content; it is not a fully general multimodal OpenAI implementation.

<details>
<summary><b>Python SDK example</b></summary>

```python
# pip install openai
import os
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8080/v1",
    api_key=os.environ["TOMATO_API_KEY"],
)

response = client.chat.completions.create(
    model="auto",
    messages=[{"role": "user", "content": "Explain circuit breakers."}],
    max_tokens=128,
)

print(response.choices[0].message.content)
```

Store the real team key in your environment, not in source control.

</details>

<details>
<summary><b>Useful API surfaces and response headers</b></summary>

| Endpoint | Purpose |
| :--- | :--- |
| `POST /v1/chat/completions` | Team-authenticated inference |
| `GET /v1/models` | Enabled model list |
| `GET /api/admin/gateway` | Administrator gateway configuration |
| `GET /api/analytics/overview` | Aggregate request and cost analytics |
| `GET /api/traces/{trace_id}` | Individual trace details |
| `POST /api/evals/runs` | Queue an evaluation |
| `POST /api/agent/sessions/{session_id}/chat` | Interact with mock refund agent |
| `GET /health`, `GET /ready` | Operational status |
| `GET /openapi.json` | API schema |

Response headers include `X-Request-ID`, `X-Tomato-Provider`, `X-Tomato-Fallback-Count`, `X-Tomato-Cache`, `X-Tomato-Accounting`, and available token/cost fields. Streaming accounting is finalized when usage is known; not every response includes every field.

</details>

## Verification and scope

The existing repository documents local verification of the core milestones below. The screenshots for this README were freshly captured from the current frontend build, using the built-in demo dataset; they do **not** establish production load, live provider health or benchmark results.

| Milestone | Implementation status |
| :--- | :--- |
| M1 · OpenAI-compatible inference | Implemented: chat, streaming and tools |
| M2 · Reliability | Implemented: routing, retries, fallback, circuit breakers |
| M3 · Governance | Implemented: team budgets, RPM and usage accounting |
| M4 · Semantic cache | Implemented: team-isolated eligible matching |
| M5 · Safety | Implemented: pattern-based PII, blocked topics and schema repair |
| M6 · Prompt lifecycle | Implemented: versions, datasets, evaluation jobs and promotion |
| M7 · Observability | Implemented: async traces and analytics |
| M8 · Reference agent | Implemented: mock refund workflow with confirmation |
| G1 · Dashboard | Implemented: seven pages, demo and live modes |
| G2 · Concurrent streaming benchmark | No benchmark report or load-test module is present in this checkout; do not treat it as verified |
| G3 · Shadow traffic | Not implemented |

Run the backend regression suite:

```powershell
& ".\.venv\Scripts\python.exe" -m pytest backend\tests -q
```

Build the frontend:

```powershell
Set-Location frontend
npm ci
npm run build
```

The browser smoke script at [frontend/tests/ui-smoke.mjs](frontend/tests/ui-smoke.mjs) checks demo navigation and live authentication. Run both local servers, set the temporary local password in `TOMATO_TEST_ADMIN_PASSWORD`, install Microsoft Edge if needed, and execute `node tests/ui-smoke.mjs` from `frontend`.

Existing live checks in [scripts](scripts/) cover providers, gateway, guardrails, prompts, observability and the refund agent. They may make billable provider calls. Run them only in your own authorized environment.

### Controlled evaluation hooks

The evaluation and chaos hooks are for dedicated, controlled test environments only. Enable `ENABLE_EVAL_HOOKS` and `ENABLE_CHAOS_TESTING` there if needed.

- `POST /api/eval/team`: provision a controlled test team.
- `GET /api/eval/providers`: inspect configured models.
- `X-Tomato-Chaos: fail-provider=gemini`: inject a provider failure for a resilience test.

Keep these hooks disabled outside a controlled evaluation environment.

## Security, deployment and limitations

- Administrator tokens and team API keys serve different purposes. Team keys are stored as keyed hashes; provider credentials remain server-side.
- The demo data is synthetic and read-only. Production configuration and credentials must never be published.
- Pattern-based PII redaction is not enterprise DLP. Semantic matching is conservative, and configured cost rates are estimates rather than invoices.
- Fallback cannot transparently switch providers after partial content has already been delivered.
- The service currently shares one FastAPI lifecycle. Horizontal scaling, independently deployed workers, shadow traffic, online A/B routing and MCP integration are future work.
- [Dockerfile](Dockerfile) builds the frontend and backend into a single runtime image; [render.yaml](render.yaml) configures deployment from `main` with external PostgreSQL and Redis. This does not establish the health of any deployed service.

## Further reading

- [Detailed system architecture and data model](ARCHITECTURE.md)
- [AI usage and development notes](AI_USAGE.md)
- [Database migrations](supabase/migrations/)
- [Backend tests](backend/tests/)
- [Frontend implementation](frontend/src/)
- [Deployment bootstrap](deployment/)

---

<div align="center">

**Tomato AI** · Built to make AI application infrastructure observable, governed and reliable.

[Source repository](https://github.com/lochanharishwar/TOMATO-AI)

</div>
