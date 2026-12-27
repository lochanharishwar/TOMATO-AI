import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  BookOpen, Code2, Copy, KeyRound, Play,
  Network, Database, ShieldCheck, Layers3,
  RefreshCw, ExternalLink, Search
} from 'lucide-react'

import { api } from '../lib/api'
import './gateway.css'
import './documentation.css'

type Operation = {
  summary?: string
  description?: string
  tags?: string[]
  parameters?: unknown[]
  requestBody?: unknown
  responses?: unknown
  security?: unknown[]
}

type OpenApi = {
  info?: {
    title?: string
    version?: string
  }
  paths: Record<string, Record<string, Operation>>
}

type Endpoint = {
  method: string
  path: string
  operation: Operation
}

const errors = [
  ['400', 'Invalid request or unsupported options', 'Check request parameters.'],
  ['401', 'Authentication failed', 'Use a valid team key or admin token.'],
  ['403', 'Policy or permission denied', 'Review team status and guardrails.'],
  ['422', 'Request validation failed', 'Check the expected JSON fields.'],
  ['429', 'Rate limit or budget exhausted', 'Review RPM and remaining budget.'],
  ['503', 'No suitable provider available', 'Check provider configuration and availability.'],
]

const topics = [
  {
    title: 'Authentication',
    body: 'Create a team API key in Gateway & Teams. Send it as an Authorization Bearer token. Team keys authenticate inference requests; administrator tokens protect management APIs.',
  },
  {
    title: 'Routing and resilience',
    body: 'Use model: auto to apply your team routing policy. Explicit known models can be requested directly. Retryable failures use bounded retries, backoff, circuit breakers and provider fallback.',
  },
  {
    title: 'Budgets and rate limits',
    body: 'Teams have token and INR budgets, while keys have request-rate limits. Budget reservations protect against concurrent overspending. Accounting uses reported provider token counts and configured model prices.',
  },
  {
    title: 'Semantic cache',
    body: 'The gateway uses team-isolated embeddings and pgvector similarity search. Cache eligibility, request configuration, normalization safety, thresholds and TTL protect against unsuitable matches.',
  },
  {
    title: 'Guardrails',
    body: 'Phone numbers, email addresses, Aadhaar and PAN patterns are redacted before provider requests and trace persistence. Team blocked topics are enforced. JSON-schema responses are validated with one repair attempt.',
  },
  {
    title: 'Prompt registry',
    body: 'Save immutable prompt versions, render template variables and explicitly promote a saved version to production. Promotion does not require an application deployment.',
  },
  {
    title: 'Evaluation runner',
    body: 'Compare two prompt versions across two models using a stored dataset. Background jobs calculate accuracy, measured latency and recorded cost for each version-model combination.',
  },
  {
    title: 'Observability',
    body: 'Gateway traces include route, provider, model, tokens, latency, recorded cost, cache outcomes and fallback counts. Redis Streams decouples trace persistence from the inference response.',
  },
  {
    title: 'Refund agent',
    body: 'The reference agent calls the gateway, retrieves mock orders, checks eligibility and requires explicit confirmation before writing a mock refund. No real payments are initiated.',
  },
]

export default function Documentation() {

  const defaultBase = import.meta.env.DEV
    ? 'http://127.0.0.1:8080'
    : import.meta.env.VITE_API_BASE_URL || window.location.origin

  const [base, setBase] = useState(defaultBase)
  const [spec, setSpec] = useState<OpenApi | null>(null)
  const [health, setHealth] = useState('Checking')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState('getting-started')
  const [language, setLanguage] = useState('powershell')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState('POST /v1/chat/completions')

  const apiBase = base.replace(/\/+$/, '')

  async function refresh() {
    setLoading(true)
    setError('')

    try {
      const results = await Promise.allSettled([
        api<OpenApi>('/openapi.json'),
        api('/ready'),
      ])

      if (results[0].status === 'fulfilled') {
        if (!results[0].value.paths) {
          throw new Error('Invalid OpenAPI response.')
        }

        setSpec(results[0].value)
      } else {
        setError('Could not retrieve the OpenAPI specification.')
      }

      setHealth(
        results[1].status === 'fulfilled'
          ? 'Ready'
          : 'Unavailable'
      )

    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value)
      setNotice('Copied to clipboard.')
    } catch {
      setError('Clipboard unavailable. Select and copy the example manually.')
    }
  }

  const endpoints: Endpoint[] = Object.entries(spec?.paths ?? {})
    .flatMap(([path, methods]) =>
      Object.entries(methods)
        .filter(([method]) =>
          ['get', 'post', 'patch', 'delete', 'put'].includes(method)
        )
        .map(([method, operation]) => ({
          method: method.toUpperCase(),
          path,
          operation,
        }))
    )

  const filtered = endpoints.filter(endpoint =>
    `${endpoint.method} ${endpoint.path} ${endpoint.operation.summary ?? ''}`
      .toLowerCase()
      .includes(search.toLowerCase())
  )

  const operation = endpoints.find(endpoint =>
    `${endpoint.method} ${endpoint.path}` === selected
  )

  const examples: Record<string, string> = {

    powershell: `$body = @{
    model = "auto"
    messages = @(
        @{
            role = "user"
            content = "Explain semantic caching in one sentence."
        }
    )
    max_tokens = 128
} | ConvertTo-Json -Depth 8

Invoke-RestMethod \`
    -Uri "${apiBase}/v1/chat/completions" \`
    -Method POST \`
    -Headers @{
        Authorization = "Bearer $env:TOMATO_API_KEY"
    } \`
    -ContentType "application/json" \`
    -Body $body`,

    python: `# Install: python -m pip install openai
import os
from openai import OpenAI

client = OpenAI(
    base_url="${apiBase}/v1",
    api_key=os.environ["TOMATO_API_KEY"],
)

response = client.chat.completions.create(
    model="auto",
    messages=[
        {
            "role": "user",
            "content": "Explain semantic caching in one sentence."
        }
    ],
    max_tokens=128,
)

print(response.choices[0].message.content)`,

    javascript: `// Node.js 18+
const response = await fetch(
  "${apiBase}/v1/chat/completions",
  {
    method: "POST",
    headers: {
      "Authorization": "Bearer " + process.env.TOMATO_API_KEY,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      model: "auto",
      messages: [{
        role: "user",
        content: "Explain semantic caching in one sentence."
      }],
      max_tokens: 128
    })
  }
);

if (!response.ok) {
  throw new Error(await response.text());
}

const result = await response.json();
console.log(result.choices[0].message.content);`,

    streaming: `import os
from openai import OpenAI

client = OpenAI(
    base_url="${apiBase}/v1",
    api_key=os.environ["TOMATO_API_KEY"],
)

stream = client.chat.completions.create(
    model="auto",
    messages=[
        {"role": "user", "content": "Explain circuit breakers."}
    ],
    stream=True,
    stream_options={"include_usage": True},
)

for chunk in stream:
    if chunk.choices:
        print(chunk.choices[0].delta.content or "", end="")`,

    tools: JSON.stringify({
      model: 'auto',
      messages: [{
        role: 'user',
        content: 'Retrieve order ORD-1001.',
      }],
      tools: [{
        type: 'function',
        function: {
          name: 'get_order',
          description: 'Look up an order by its ID',
          parameters: {
            type: 'object',
            properties: {
              order_id: { type: 'string' },
            },
            required: ['order_id'],
          },
        },
      }],
      tool_choice: 'auto',
    }, null, 2),

    schema: JSON.stringify({
      model: 'auto',
      messages: [{
        role: 'user',
        content: 'Classify this request: My order arrived damaged.',
      }],
      response_format: {
        type: 'json_schema',
        json_schema: {
          name: 'classification',
          schema: {
            type: 'object',
            properties: {
              category: { type: 'string' },
            },
            required: ['category'],
            additionalProperties: false,
          },
        },
      },
    }, null, 2),

    chaos: `$body = @{
    model = "auto"
    messages = @(
        @{ role = "user"; content = "Return TOMATO" }
    )
    max_tokens = 64
} | ConvertTo-Json -Depth 8

Invoke-RestMethod \`
    -Uri "${apiBase}/v1/chat/completions" \`
    -Method POST \`
    -Headers @{
        Authorization = "Bearer $env:TOMATO_API_KEY"
        "X-Tomato-Chaos" = "fail-provider=gemini"
        "X-Tomato-Cache" = "bypass"
    } \`
    -ContentType "application/json" \`
    -Body $body`,
  }

  function codeBlock(value: string) {
    return (
      <div className="doc-code">
        <button className="doc-copy"
          onClick={() => void copy(value)}>
          <Copy size={13} /> Copy
        </button>
        <pre>{value}</pre>
      </div>
    )
  }

  return (
    <div className="gw-page">
      <header className="gw-heading">
        <div>
          <h1>Documentation</h1>
          <p>API reference, developer guides and platform architecture.</p>
        </div>

        <div className="doc-actions">
          <span className={`gw-status ${health === 'Ready' ? 'active' : 'suspended'}`}>
            {health}
          </span>

          <button className="gw-button"
            disabled={loading}
            onClick={() => void refresh()}>
            <RefreshCw size={14} />
            Refresh
          </button>

          <Link className="gw-primary" to="/gateway">
            <KeyRound size={14} /> Get API key
          </Link>
        </div>
      </header>

      {error && <div className="gw-message gw-error" role="alert">{error}</div>}
      {notice && <div className="gw-message gw-success" role="status">{notice}</div>}

      <div className="doc-tabs">
        {[
          ['getting-started', 'Getting started'],
          ['reference', 'API reference'],
          ['examples', 'Examples'],
          ['architecture', 'Architecture'],
          ['guides', 'Guides'],
        ].map(([id, label]) => (
          <button key={id}
            className={tab === id ? 'gw-choice chosen' : 'gw-choice'}
            aria-pressed={tab === id}
            onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'getting-started' && (
        <div className="doc-main-grid">

          <div className="doc-stack">

            <section className="gw-panel">
              <h2><BookOpen size={18} /> Getting started</h2>

              <div className="doc-steps">
                <div>
                  <span>1</span>
                  <div>
                    <strong>Create a team</strong>
                    <p>Set budgets, routing policies and guardrails.</p>
                    <Link to="/gateway">Open Gateway &amp; Teams</Link>
                  </div>
                </div>

                <div>
                  <span>2</span>
                  <div>
                    <strong>Generate a team API key</strong>
                    <p>Store it securely in TOMATO_API_KEY.</p>
                    <code>$env:TOMATO_API_KEY = "your-team-key"</code>
                  </div>
                </div>

                <div>
                  <span>3</span>
                  <div>
                    <strong>Send your first request</strong>
                    <p>Use the OpenAI-compatible chat completions endpoint.</p>
                  </div>
                </div>
              </div>
            </section>

            <section className="gw-panel">
              <h2><Code2 size={17} /> Quick example</h2>

              <div className="doc-language-tabs">
                {[
                  ['powershell', 'PowerShell'],
                  ['python', 'Python'],
                  ['javascript', 'JavaScript'],
                  ['streaming', 'Streaming'],
                ].map(([id, label]) => (
                  <button key={id}
                    className={language === id ? 'gw-choice chosen' : 'gw-choice'}
                    aria-pressed={language === id}
                    onClick={() => setLanguage(id)}>
                    {label}
                  </button>
                ))}
              </div>

              {codeBlock(examples[language] ?? examples.powershell)}
            </section>

            <section className="gw-panel">
              <h2>Response metadata</h2>

              <div className="gw-table">
                <table>
                  <thead>
                    <tr><th>Header</th><th>Meaning</th></tr>
                  </thead>
                  <tbody>
                    {[
                      ['X-Request-ID', 'Gateway request identifier'],
                      ['X-Tomato-Provider', 'Selected provider or cache'],
                      ['X-Tomato-Fallback-Count', 'Recorded fallback count'],
                      ['X-Tomato-Cache', 'Cache outcome'],
                      ['X-Tomato-Cost-INR', 'Accounted cost when available'],
                      ['X-Tomato-Accounting', 'Usage accounting status'],
                      ['X-Tomato-PII-Redactions', 'Number of redactions'],
                    ].map(([header, description]) => (
                      <tr key={header}>
                        <td><code>{header}</code></td>
                        <td>{description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="gw-muted">
                Streaming usage is available at completion when reported.
                Some headers are only available for non-streaming requests.
              </p>
            </section>
          </div>

          <div className="doc-stack">
            <section className="gw-panel">
              <h2><Play size={18} /> Try it out</h2>
              <p className="gw-muted">
                Send real requests, inspect responses and test streaming
                in the API Playground.
              </p>
              <Link className="gw-primary doc-full" to="/playground">
                Open API Playground
              </Link>
            </section>

            <section className="gw-panel">
              <h2>API configuration</h2>
              <label>Base URL for examples
                <input value={base}
                  onChange={e => setBase(e.target.value)} />
              </label>
              <code className="doc-url">{apiBase}/v1</code>
              <p className="gw-muted">
                Changing this value only changes the code examples.
              </p>
            </section>

            <section className="gw-panel">
              <h2><Layers3 size={18} /> Platform API</h2>

              <div className="doc-stat">
                <strong>{spec ? endpoints.length : 'N/A'}</strong>
                <span>OpenAPI operations</span>
              </div>

              <div className="doc-stat">
                <strong>{spec?.info?.version ?? 'N/A'}</strong>
                <span>API version</span>
              </div>

              <button className="gw-button doc-full"
                onClick={() => setTab('reference')}>
                Browse API reference
              </button>

              <a className="gw-button doc-full"
                href={`${apiBase}/openapi.json`}
                target="_blank" rel="noreferrer">
                Open OpenAPI JSON <ExternalLink size={13} />
              </a>
            </section>

            <section className="gw-panel">
              <h2>Common error codes</h2>
              {errors.map(([status, meaning]) => (
                <div className="doc-error" key={status}>
                  <span>{status}</span>
                  <p>{meaning}</p>
                </div>
              ))}
            </section>
          </div>
        </div>
      )}

      {tab === 'reference' && (
        <div className="doc-reference-grid">
          <section className="gw-panel">
            <h2><Search size={17} /> API reference</h2>

            <input placeholder="Search endpoints..."
              value={search}
              onChange={e => setSearch(e.target.value)} />

            <div className="doc-endpoint-list">
              {filtered.map(endpoint => (
                <button key={`${endpoint.method} ${endpoint.path}`}
                  className={`doc-endpoint ${
                    selected === `${endpoint.method} ${endpoint.path}`
                      ? 'selected'
                      : ''
                  }`}
                  onClick={() =>
                    setSelected(`${endpoint.method} ${endpoint.path}`)
                  }>

                  <span className={`doc-method ${endpoint.method.toLowerCase()}`}>
                    {endpoint.method}
                  </span>

                  <span>{endpoint.path}</span>
                </button>
              ))}
            </div>

            {!filtered.length && (
              <p className="gw-empty">No matching endpoints.</p>
            )}
          </section>

          <section className="gw-panel">
            {operation ? (
              <>
                <h2>
                  <span className={`doc-method ${operation.method.toLowerCase()}`}>
                    {operation.method}
                  </span>
                  {operation.path}
                </h2>

                <p>{operation.operation.summary}</p>
                <p className="gw-muted">{operation.operation.description}</p>

                <h3>Request URL</h3>
                {codeBlock(`${apiBase}${operation.path}`)}

                <h3>Parameters</h3>
                {codeBlock(JSON.stringify(
                  operation.operation.parameters ?? [],
                  null,
                  2,
                ))}

                <h3>Request body schema</h3>
                {codeBlock(JSON.stringify(
                  operation.operation.requestBody ?? {},
                  null,
                  2,
                ))}

                <h3>Response schemas</h3>
                {codeBlock(JSON.stringify(
                  operation.operation.responses ?? {},
                  null,
                  2,
                ))}

                <p className="gw-muted">
                  Schema references resolve in the full OpenAPI document.
                  Management operations require administrator authentication.
                </p>
              </>
            ) : (
              <p className="gw-empty">Select an API endpoint.</p>
            )}
          </section>
        </div>
      )}

      {tab === 'examples' && (
        <div className="doc-stack">

          <section className="gw-panel">
            <h2>Streaming responses</h2>
            <p className="gw-muted">
              Server-sent events deliver completion chunks.
              Schema-validated responses may be buffered before delivery.
            </p>
            {codeBlock(examples.streaming)}
          </section>

          <section className="gw-panel">
            <h2>Tool calling</h2>
            <p className="gw-muted">
              The gateway forwards supported tool descriptions and returns
              tool calls. The client is responsible for tool execution.
            </p>
            {codeBlock(examples.tools)}
          </section>

          <section className="gw-panel">
            <h2>JSON-schema output</h2>
            <p className="gw-muted">
              Invalid structured output receives one automatic repair attempt.
            </p>
            {codeBlock(examples.schema)}
          </section>

          <section className="gw-panel">
            <h2>Chaos testing</h2>
            <p className="gw-muted">
              Requires ENABLE_CHAOS_TESTING=true on the server.
              Cache bypass ensures the request reaches the routing engine.
            </p>
            {codeBlock(examples.chaos)}
          </section>
        </div>
      )}

      {tab === 'architecture' && (
        <div className="doc-stack">

          <section className="gw-panel">
            <h2><Network size={18} /> System architecture</h2>

            <div className="doc-architecture">
              <div className="doc-node">
                <Code2 size={22} />
                <strong>Client application</strong>
                <small>OpenAI-compatible request</small>
              </div>

              <div className="doc-connector">↓</div>

              <div className="doc-node doc-main-node">
                <ShieldCheck size={23} />
                <strong>Tomato Gateway</strong>
                <small>
                  Authentication · Limits · Guardrails · Routing · Cache
                </small>
              </div>

              <div className="doc-connector">↓</div>

              <div className="doc-node-grid">
                <div className="doc-node">
                  <strong>Gemini</strong>
                  <small>Provider adapter</small>
                </div>

                <div className="doc-node">
                  <strong>Groq</strong>
                  <small>Provider adapter</small>
                </div>
              </div>

              <div className="doc-connector">
                Supporting services and storage
              </div>

              <div className="doc-node-grid">
                <div className="doc-node">
                  <Database size={20} />
                  <strong>PostgreSQL + pgvector</strong>
                  <small>Teams, budgets, prompts, cache, traces</small>
                </div>

                <div className="doc-node">
                  <Layers3 size={20} />
                  <strong>Redis</strong>
                  <small>Rate limits, breaker state, trace queue</small>
                </div>

                <div className="doc-node">
                  <strong>Control plane</strong>
                  <small>Administrator APIs and React dashboard</small>
                </div>

                <div className="doc-node">
                  <strong>Background workers</strong>
                  <small>Trace persistence and evaluations</small>
                </div>
              </div>
            </div>

            <p className="gw-muted">
              Components are logical runtime boundaries.
              The current backend manages gateway, control-plane and worker
              lifecycles in the FastAPI application.
            </p>
          </section>

          <section className="gw-panel">
            <h2>Request lifecycle</h2>

            <ol className="doc-lifecycle">
              <li>Authenticate the team key and resolve its configuration.</li>
              <li>Enforce limits, budgets and input guardrails.</li>
              <li>Check whether the request is eligible for caching.</li>
              <li>Select a model and reserve estimated usage.</li>
              <li>Call the provider, applying bounded fallback when necessary.</li>
              <li>Validate structured responses and reconcile reported usage.</li>
              <li>Return the response and enqueue trace data asynchronously.</li>
            </ol>

            <p className="gw-muted">
              Once an SSE response begins, switching providers mid-stream
              is not transparent. A stream failure must be reported rather
              than combining incompatible partial answers.
            </p>
          </section>
        </div>
      )}

      {tab === 'guides' && (
        <div className="doc-stack">
          <section className="gw-panel">
            <h2>Platform guides</h2>

            {topics.map(topic => (
              <details className="doc-guide" key={topic.title}>
                <summary>{topic.title}</summary>
                <p>{topic.body}</p>
              </details>
            ))}
          </section>

          <section className="gw-panel">
            <h2>Evaluation test hooks</h2>
            <p className="gw-muted">
              Enabled only when ENABLE_EVAL_HOOKS=true.
            </p>

            <div className="doc-hook">
              <span className="doc-method post">POST</span>
              <code>/api/eval/team</code>
            </div>
            {codeBlock(JSON.stringify({
              rpm: 60,
              budget_inr: 20,
              blocked_topics: [],
            }, null, 2))}

            <div className="doc-hook">
              <span className="doc-method get">GET</span>
              <code>/api/eval/providers</code>
            </div>

            <p className="gw-muted">
              The provider endpoint returns provider names accepted by
              the chaos-testing header.
            </p>
          </section>

          <section className="gw-panel">
            <h2>Troubleshooting</h2>

            <div className="gw-table">
              <table>
                <thead>
                  <tr><th>Code</th><th>Meaning</th><th>Action</th></tr>
                </thead>
                <tbody>
                  {errors.map(([status, meaning, action]) => (
                    <tr key={status}>
                      <td>{status}</td>
                      <td>{meaning}</td>
                      <td>{action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

    </div>
  )
}