# Tomato AI Platform - System Architecture

## System Diagram

~~~mermaid
flowchart TD
    Client[Product applications] --> Gateway[OpenAI-compatible Gateway]
    Agent[Refund agent] --> Gateway
    Admin[React Dashboard] --> Control[Control Plane]
    Gateway --> Auth[Team Authentication]
    Auth --> Limits[Budget and Rate Limits]
    Limits --> Guards[PII and Policy Guardrails]
    Guards --> Cache[Semantic Cache]
    Cache --> Router[Routing and Circuit Breakers]
    Router --> Gemini[Gemini]
    Router --> Groq[Groq]
    Gateway --> Queue[Redis Trace Stream]
    Queue --> Worker[Trace Worker]
    Worker --> DB[(PostgreSQL)]
    Cache --> DB
    Control --> DB
    Control --> Eval[Evaluation Worker]
    Eval --> Gateway
    Limits --> Redis[(Redis)]
    Router --> Redis
~~~

## Components

| Component | Purpose |
|---|---|
| Gateway | Auth, routing, streaming and guardrails |
| Control plane | Teams, keys, prompts and policies |
| PostgreSQL | Persistent data and accounting |
| pgvector | Semantic similarity |
| Redis | Rate limits, breakers and trace queue |
| Evaluation worker | Prompt and model comparisons |
| Reference agent | Tool-driven refund resolution |

Gateway, control plane and workers have logical boundaries.
The current implementation uses a shared FastAPI application lifecycle.
PostgreSQL and Redis run separately.

## Request Hot Path

~~~mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant D as Database
    participant R as Redis
    participant P as Provider
    C->>G: Chat completion
    G->>D: Authenticate team
    G->>R: Rate limit
    G->>G: Guardrails
    G->>D: Eligible cache lookup
    G->>D: Reserve budget
    G->>P: Call selected provider
    P-->>G: Response chunks
    G-->>C: SSE or JSON response
    G->>D: Usage reconciliation
    G-->>R: Enqueue trace
~~~

The gateway performs authentication, limits, policy enforcement,
routing and budget reservation before inference.

Streaming usage is reconciled when usage is available at completion.
A separate asynchronous pipeline persists traces without blocking
on trace database writes.

## Routing and Circuit Breakers

The routing engine supports cheapest, fastest and quality policies.

Unknown model names use team policy.
Known models identify their associated provider configuration.

Retryable failures use bounded retries, backoff and fallback.

~~~mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: Failure threshold reached
    Open --> HalfOpen: Cooldown elapsed
    HalfOpen --> Closed: Successful probe
    HalfOpen --> Open: Failed probe
~~~

Provider failover happens before response delivery.
A provider cannot be switched transparently after partial stream
content has already been returned.

## Budgets

Before a provider request, the gateway reserves estimated tokens
and cost using a transactional database operation.

Reported provider token usage reconciles the reservation.

If usage is unknown, the accounting ledger records uncertainty.
Configured INR rates are estimates of cost rather than invoices.

## Semantic Cache

The gateway uses Gemini embeddings and pgvector.

Correctness controls:

- Team isolation.
- Exact request hashes.
- Compatible request configuration.
- Conservative normalization.
- Similarity thresholds.
- TTL expiration.
- Cache eligibility checks.
- No caching of incomplete or unsafe answers.

The implementation prioritizes safe misses over aggressive hits.

## Guardrails

Phone, email, Aadhaar and PAN patterns are redacted.

Blocked topics are checked before inference.

JSON-schema output is validated and receives one automatic
repair attempt when applicable.

Pattern detection does not guarantee complete identification
of sensitive information.

## Prompt Registry and Evals

~~~mermaid
flowchart LR
    P[Prompt] --> V1[Version 1]
    P --> V2[Version 2]
    D[Dataset] --> E[Evaluation runner]
    V1 --> E
    V2 --> E
    E --> M[Gemini and Groq]
    M --> R[Accuracy Latency Cost]
    R --> H[Human promotion]
    H --> Prod[Production version]
~~~

Prompt versions are immutable.

Template variables are rendered using evaluation dataset inputs.
Promotion updates the active version without a deployment.

## Data Model

~~~mermaid
erDiagram
    TEAMS ||--o{ API_KEYS : owns
    TEAMS ||--o{ USAGE_LEDGER : records
    TEAMS ||--o{ SEMANTIC_CACHE : contains
    TEAMS ||--o{ REQUEST_TRACES : generates
    REQUEST_TRACES ||--o{ TRACE_EVENTS : includes
    TEAMS ||--o{ PROMPTS : owns
    PROMPTS ||--o{ PROMPT_VERSIONS : versions
    TEAMS ||--o{ DATASETS : owns
    DATASETS ||--o{ DATASET_ITEMS : contains
    DATASETS ||--o{ EVALUATION_RUNS : evaluates
    EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : produces
    PROMPT_VERSIONS ||--o{ EVALUATION_RESULTS : tests
    TEAMS ||--o{ AGENT_SESSIONS : runs
    ORDERS ||--o{ AGENT_SESSIONS : concerns
    ORDERS ||--o| REFUNDS : refunded
~~~

## Reference Agent

Tools:

- get_order
- check_refund_eligibility
- issue_refund

The agent communicates with models through the gateway.

Deterministic policy checks, explicit confirmation, order scoping
and transactional constraints protect the mock refund action.

## Failure Modes and Trade-offs

| Failure | Current behavior |
|---|---|
| Provider unavailable | Retry and fallback |
| Budget exhausted | HTTP 429 |
| Invalid structured output | One repair attempt |
| Interrupted stream | Stream error reported |
| Trace queue saturation | Prioritize hot-path availability |
| Incorrect cache candidate | Conservative matching and bypass |
| Duplicate refund | Database constraints and policy checks |

## Scaling at 10x Traffic

Potential bottlenecks include:

1. Database connection-pool capacity.
2. Budget reservation contention.
3. Provider quotas.
4. Redis throughput.
5. Embedding generation.
6. Trace worker backlog.

Future improvements include independent workers, gateway replicas,
larger or tuned connection pools, partitioned trace storage
and provider-aware admission control.

These are architectural expectations, not measured production
capacity guarantees.

## Security

Team keys are hashed.
Provider credentials stay server-side.
Administrator actions require administrator authentication.

Evaluation and chaos hooks are intended for controlled environments.