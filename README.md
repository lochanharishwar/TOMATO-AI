# Tomato AI Platform

An OpenAI-compatible AI gateway and internal developer platform built
for India AI Open - AI Engineer, Scale.

## Overview

Tomato AI centralizes access to Gemini and Groq through one gateway.
It provides routing, failover, budgets, caching, guardrails, prompt
management, evaluation jobs and observability.

A reference refund-resolution agent demonstrates the gateway using
real LLM tool calls against mock orders.

## Technology Stack

| Component | Technology |
|---|---|
| Gateway | Python, FastAPI, Uvicorn |
| Frontend | React, TypeScript, Vite |
| Database | PostgreSQL 16 |
| Semantic search | pgvector |
| Queue and rate limits | Redis |
| Providers | Gemini and Groq |
| Embeddings | Gemini embeddings |
| Streaming | Server-sent events |
| Infrastructure | Docker Compose |
| Testing | Pytest, HTTPX, Playwright |

## Feature Status

| Requirement | Implementation | Local verification |
|---|---|---|
| M1 | OpenAI-compatible gateway, streaming, tools | Passed |
| M2 | Routing, retries, fallback, circuit breakers | Passed |
| M3 | INR budgets, token budgets, RPM limits | Passed |
| M4 | Team-isolated semantic cache | Passed |
| M5 | PII redaction, blocked topics, schema repair | Passed |
| M6 | Prompt versions, datasets, evaluations, promotion | Passed |
| M7 | Async traces and analytics | Passed |
| M8 | Tool-driven refund agent | Passed |
| G1 | Seven-page administrator dashboard | Passed |
| G2 | Concurrent streaming benchmark | See measured report |
| G3 | Shadow traffic | Not implemented |

Verification results represent local development tests.
Public deployment validation is separate.

## Dashboard

- Overview
- Gateway & Teams
- Prompts & Evals
- Traces
- Refund Agent
- API Playground
- Documentation

Seven pages passed automated browser smoke tests.
Zero JavaScript exceptions and failed monitored API requests were recorded.

Route-based lazy loading reduced the initial JavaScript entry bundle
from approximately 822.75 kB to 275.09 kB before compression.

## Local Setup

Prerequisites:

- Python 3.11
- Node.js and npm
- Docker Desktop
- Git
- Gemini and Groq credentials

### Install backend dependencies

    python -m venv .venv
    & ".\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt

### Configure environment

    & ".\.venv\Scripts\python.exe" -m scripts.init_local_env

The helper generates local credentials and securely requests provider keys.
Existing environment files are preserved.

See .env.example and frontend/.env.example.

### Start database and Redis

    docker compose up -d --wait

### Apply migrations

Run the following PowerShell commands:

    Get-ChildItem "supabase\migrations" -Filter "*.sql" |
    Sort-Object Name |
    ForEach-Object {
        docker compose cp $_.FullName "postgres:/tmp/$($_.Name)"
        docker compose exec -T postgres psql -U tomato -d tomato -v ON_ERROR_STOP=1 -f "/tmp/$($_.Name)"
        if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
    }

Seed mock orders:

    docker compose cp supabase/seed.sql postgres:/tmp/seed.sql
    docker compose exec -T postgres psql -U tomato -d tomato -v ON_ERROR_STOP=1 -f /tmp/seed.sql

Verify real providers and pricing:

    & ".\.venv\Scripts\python.exe" -m scripts.verify_providers
    & ".\.venv\Scripts\python.exe" -m scripts.configure_pricing

### Window 1 - Backend

    & ".\.venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8080

### Window 2 - Frontend

    Set-Location frontend
    npm ci
    npm run dev -- --host 127.0.0.1 --port 5173

Open http://127.0.0.1:5173

## Test Login

The local administrator password is generated in .env.

Retrieve it securely on your own workstation:

    & ".\.venv\Scripts\python.exe" -c "from backend.core.config import get_settings; print(get_settings().admin_password.get_secret_value())" | Set-Clipboard

Paste the password into the dashboard login form.

Deployment must use separate credentials.
Personal provider keys and production credentials must not be published.

## Gateway API

POST /v1/chat/completions

Headers:

    Authorization: Bearer YOUR_TEAM_KEY
    Content-Type: application/json

Example request:

    {
      "model": "auto",
      "messages": [
        {
          "role": "user",
          "content": "Explain semantic caching."
        }
      ],
      "max_tokens": 128
    }

Set stream to true for SSE streaming.

## Evaluation Hooks

Enable only in a dedicated evaluation environment:

    ENABLE_EVAL_HOOKS=true
    ENABLE_CHAOS_TESTING=true

POST /api/eval/team

    {
      "rpm": 60,
      "budget_inr": 20,
      "blocked_topics": []
    }

GET /api/eval/providers

The chaos header is:

    X-Tomato-Chaos: fail-provider=gemini

An unknown model such as auto routes using the team's policy.

## Testing

Backend:

    & ".\.venv\Scripts\python.exe" -m pytest backend\tests -q

Recorded local result: 49 passed.

Real provider verification:

    & ".\.venv\Scripts\python.exe" -m scripts.verify_providers
    & ".\.venv\Scripts\python.exe" -m scripts.verify_gateway
    & ".\.venv\Scripts\python.exe" -m scripts.verify_guardrails
    & ".\.venv\Scripts\python.exe" -m scripts.verify_prompts
    & ".\.venv\Scripts\python.exe" -m scripts.verify_refund_agent

These scripts make real provider calls and may consume tokens.

Production frontend build:

    Set-Location frontend
    npm ci
    npm run build

Browser smoke testing:

Start both servers and configure the temporary local administrator
password in TOMATO_TEST_ADMIN_PASSWORD.

    Set-Location frontend
    node tests/ui-smoke.mjs

The test uses Microsoft Edge.

Load test:

    & ".\.venv\Scripts\python.exe" -m load_tests.benchmark_gateway

Stop the normal backend before benchmarking.

The benchmark uses a simulated provider adapter with real gateway
processing, database, Redis, accounting and SSE streaming.

See docs/LOAD_TEST.md and load_tests/results.json if generated.

## Refund Agent

The reference agent:

- Retrieves mock orders.
- Checks deterministic eligibility rules.
- Requires explicit user confirmation.
- Creates a mock refund.
- Prevents duplicate refunds.
- Links tool activity to gateway traces.

No actual payments are initiated.

## Security and Limitations

- Team API keys are stored as keyed hashes.
- Administrator tokens and inference keys have different purposes.
- Provider credentials remain server-side.
- PII filtering is pattern-based rather than full enterprise DLP.
- Cost accounting uses configured rates and provider token usage.
- Mid-stream provider switching is not transparent after content is sent.
- Semantic matching is conservative to reduce incorrect reuse.
- Gateway, control plane and workers share the current FastAPI lifecycle.
- Shadow traffic, online A/B routing and MCP integration are not implemented.

## Documentation

- [Architecture](ARCHITECTURE.md)
- [AI usage log](AI_USAGE.md)
- [Load-test report](docs/LOAD_TEST.md), if generated.

## Future Work

Independent service deployment, horizontal scaling, distributed
budget reservations, shadow traffic and stronger tenant governance.