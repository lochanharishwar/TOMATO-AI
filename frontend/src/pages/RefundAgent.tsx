import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Bot, Package, Send, ShieldCheck, Wrench,
  RefreshCw, Plus, History, ExternalLink,
  Activity, CheckCircle2
} from 'lucide-react'
import { api, TOKEN_KEY } from '../lib/api'
import './gateway.css'
import './refund-agent.css'

type Team = {
  id: string
  name: string
  status: string
  routing_policy: string
}

type Provider = {
  name: string
  display_name: string
  model: string
  enabled: boolean
}

type Order = {
  id: string
  product_name: string
  amount_inr: number
  status: string
  payment_status: string
  delivered_at: string | null
  refundable: boolean
}

type Refund = {
  id: string
  order_id: string
  amount_inr: number
  reason?: string
  status: string
  created_at?: string
  request_id?: string
}

type Message = {
  role: string
  content: string
}

type ToolEvent = {
  name: string
  arguments: Record<string, unknown>
  result: Record<string, unknown>
  trace_id?: string
  timestamp?: string
}

type Session = {
  id: string
  team_id: string
  order_id: string
  messages: Message[]
  tool_events: ToolEvent[]
  trace_ids: string[]
  updated_at?: string
}

type AgentResult = {
  session_id: string
  reply: string
  refund: Refund | null
  eligibility: {
    eligible: boolean
    reason: string
    amount_inr?: number
  } | null
  needs_confirmation: boolean
  tool_events: ToolEvent[]
  trace_ids: string[]
  providers: unknown[]
  cost_inr: number
  unknown_cost_calls: number
  latency_ms: number
  error: string | null
  mock: boolean
}

type Trace = {
  request_id: string
  provider?: string
  model?: string
  input_tokens?: number
  output_tokens?: number
  cost_inr?: number
  latency_ms?: number
  fallback_count?: number
  status?: string
  cache_hit?: boolean
}

const base = '/api/agent'

const money = (value?: number) =>
  value == null
    ? 'N/A'
    : Number(value).toLocaleString('en-IN', {
        style: 'currency',
        currency: 'INR',
        maximumFractionDigits: 6,
      })

const date = (value?: string | null) =>
  value ? new Date(value).toLocaleString('en-IN') : 'Not delivered'

const duration = (value?: number) =>
  value == null ? 'N/A' : `${Math.round(value)} ms`

const pretty = (value: unknown) =>
  JSON.stringify(value ?? null, null, 2)

export default function RefundAgent() {

  const [teams, setTeams] = useState<Team[]>([])
  const [providers, setProviders] = useState<Provider[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [refunds, setRefunds] = useState<Refund[]>([])
  const [sessions, setSessions] = useState<Session[]>([])

  const [teamId, setTeamId] = useState('')
  const [orderId, setOrderId] = useState('')
  const [model, setModel] = useState('auto')

  const [session, setSession] = useState<Session | null>(null)
  const [last, setLast] = useState<AgentResult | null>(null)
  const [traces, setTraces] = useState<Trace[]>([])

  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [showTools, setShowTools] = useState(true)
  const [tab, setTab] = useState('conversation')

  const chatBottom = useRef<HTMLDivElement>(null)

  const order = orders.find(o => o.id === orderId)
  const team = teams.find(t => t.id === teamId)

  const recordedRefund = refunds.find(r =>
    r.order_id === orderId
  )

  const latestEligibility = last?.eligibility
    ?? [...(session?.tool_events ?? [])].reverse()
      .find(event => event.name === 'check_refund_eligibility')?.result

  const canConfirm = Boolean(
    session
    && last?.session_id === session.id
    && last?.needs_confirmation
    && last.eligibility?.eligible
    && !recordedRefund
    && !last.error
    && session.order_id === orderId
  )

  async function action(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    setNotice('')

    try {
      await work()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function loadSessions(id: string) {
    if (!id) {
      setSessions([])
      return
    }

    setSessions(await api<Session[]>(
      `${base}/sessions?team_id=${encodeURIComponent(id)}`
    ))
  }

  async function refreshOrders() {
    const [orderRows, refundRows] = await Promise.all([
      api<Order[]>(`${base}/orders`),
      api<Refund[]>(`${base}/refunds`),
    ])

    setOrders(orderRows)
    setRefunds(refundRows)
  }

  async function initialize() {

    const [config, orderRows, refundRows] = await Promise.all([
      api<{ teams: Team[], providers: Provider[] }>('/api/admin/gateway'),
      api<Order[]>(`${base}/orders`),
      api<Refund[]>(`${base}/refunds`),
    ])

    const activeTeams = config.teams.filter(
      item => item.status === 'active'
    )

    setTeams(activeTeams)
    setProviders(config.providers.filter(item => item.enabled))
    setOrders(orderRows)
    setRefunds(refundRows)

    const selectedTeam = activeTeams[0]?.id ?? ''
    setTeamId(selectedTeam)
    setOrderId(orderRows[0]?.id ?? '')

    await loadSessions(selectedTeam)

    if (!sessionStorage.getItem(TOKEN_KEY) && selectedTeam) {
      const examples = await api<Session[]>(
        `${base}/sessions?team_id=${encodeURIComponent(selectedTeam)}`
      )

      if (examples[0]) {
        setSession(examples[0])
        setOrderId(examples[0].order_id)
      }
    }
  }

  useEffect(() => {
    void action(initialize)
  }, [])

  useEffect(() => {
    const messages = chatBottom.current?.parentElement
    if (messages) messages.scrollTop = messages.scrollHeight
  }, [session?.messages?.length, sending])

  function clearConversation() {
    setSession(null)
    setLast(null)
    setTraces([])
    setMessage('')
  }

  async function changeTeam(id: string) {
    setTeamId(id)
    clearConversation()
    await loadSessions(id)
  }

  function changeOrder(id: string) {
    setOrderId(id)
    clearConversation()
  }

  async function openSession(id: string) {
    await action(async () => {
      const detail = await api<Session>(
        `${base}/sessions/${id}`
      )

      setOrderId(detail.order_id)
      setSession(detail)
      setLast(null)
      setTraces([])
      setMessage('')
      setTab('conversation')
    })
  }

  async function createSession(): Promise<Session> {
    if (!teamId || !orderId) {
      throw new Error('Select a team and mock order first.')
    }

    const created = await api<Session>(`${base}/sessions`, {
      method: 'POST',
      body: JSON.stringify({
        team_id: teamId,
        order_id: orderId,
      }),
    })

    setSession(created)
    setLast(null)
    setTraces([])

    setSessions(previous => [
      created,
      ...previous.filter(item => item.id !== created.id),
    ])

    return created
  }

  async function newConversation() {
    await action(async () => {
      await createSession()
      setMessage('')
      setNotice('New conversation created. Previous sessions are preserved.')
    })
  }

  async function send(text: string, confirmed = false) {

    if (!text.trim() || busy || sending) return

    if (confirmed && !canConfirm) return

    setSending(true)
    setTab('conversation')

    try {
      await action(async () => {

        const current = session
          && session.team_id === teamId
          && session.order_id === orderId
          ? session
          : await createSession()

        setLast(null)

        const response = await api<AgentResult>(
          `${base}/sessions/${current.id}/chat`,
          {
            method: 'POST',
            body: JSON.stringify({
              message: text.trim(),
              model,
              confirm_refund: confirmed,
            }),
          }
        )

        setLast(response)
        setMessage('')

        const detail = await api<Session>(
          `${base}/sessions/${current.id}`
        )

        setSession(detail)

        await Promise.all([
          refreshOrders(),
          loadSessions(teamId),
        ])

        if (response.error) {
          setError(response.error)
        } else if (response.refund) {
          setNotice('Mock refund recorded successfully.')
        } else if (response.needs_confirmation) {
          setNotice('Order is eligible. Explicit confirmation is required.')
        }
      })
    } finally {
      setSending(false)
    }
  }

  async function checkEligibility() {
    await send(
      `Retrieve my selected order ${orderId}, check refund eligibility using your tools, and explain the result. Do not issue a refund.`
    )
  }

  async function confirmRefund() {

    if (!canConfirm) return

    if (!window.confirm(
      `Confirm a MOCK refund for ${orderId}? No real payment will be made.`
    )) return

    await send(
      'I explicitly confirm the mock refund for my selected order. Issue it now.',
      true
    )
  }

  async function getTraces(current: Session): Promise<Trace[]> {

    const requestIds = new Set(current.trace_ids ?? [])

    if (!requestIds.size) return []

    const result = await api<Trace[]>(
      `/api/traces?team_id=${encodeURIComponent(current.team_id)}`
    )

    return result.filter(trace => requestIds.has(trace.request_id))
  }

  useEffect(() => {

    if (!session || !session.trace_ids?.length) return

    const current = session
    let cancelled = false
    let attempts = 0
    let timer: ReturnType<typeof setTimeout>

    async function poll() {
      try {
        const result = await getTraces(current)

        if (cancelled) return

        setTraces(result)
        attempts += 1

        if (result.length < current.trace_ids.length && attempts < 8) {
          timer = setTimeout(() => void poll(), 1000)
        }
      } catch {
        if (!cancelled && attempts < 8) {
          attempts += 1
          timer = setTimeout(() => void poll(), 1500)
        }
      }
    }

    void poll()

    return () => {
      cancelled = true
      clearTimeout(timer)
    }

  }, [session?.id, session?.trace_ids?.length])

  const lastIds = new Set(last?.trace_ids ?? [])

  const lastTraces = traces.filter(t =>
    lastIds.has(t.request_id)
  )

  const lastTokens = lastTraces.reduce(
    (sum, t) => sum + Number(t.input_tokens ?? 0)
      + Number(t.output_tokens ?? 0),
    0
  )

  const currentScenarios = [
    {
      title: 'Delivered and paid',
      description: 'Check a delivered mock order.',
      order: orders.find(o =>
        o.status === 'delivered'
        && o.payment_status === 'paid'
        && o.refundable
        && !refunds.some(r => r.order_id === o.id)
      ),
    },
    {
      title: 'Non-refundable order',
      description: 'Verify rejection by policy.',
      order: orders.find(o =>
        o.status === 'delivered' && !o.refundable
      ),
    },
    {
      title: 'Not delivered',
      description: 'Check an undelivered order.',
      order: orders.find(o => o.status === 'processing'),
    },
    {
      title: 'Already refunded',
      description: 'Test duplicate refund prevention.',
      order: orders.find(o =>
        refunds.some(r => r.order_id === o.id)
      ),
    },
  ]

  return (
    <div className="gw-page">
      <header className="gw-heading">
        <div>
          <h1>Refund Agent</h1>
          <p>Resolve mock customer refunds through the AI gateway.</p>
        </div>

        <div className="ra-header-actions">
          <span className="gw-status active">Mock environment</span>

          <Link className="gw-button" to="/traces">
            View traces <ExternalLink size={14} />
          </Link>

          <button className="gw-primary"
            disabled={busy || !teamId || !orderId}
            onClick={() => void newConversation()}>
            <Plus size={15} /> New conversation
          </button>
        </div>
      </header>

      {error && <div className="gw-message gw-error" role="alert">{error}</div>}
      {notice && <div className="gw-message gw-success" role="status">{notice}</div>}

      <div className="ra-tabs">
        {[
          ['conversation', 'Run agent'],
          ['sessions', 'Sessions'],
          ['refunds', 'Refund records'],
          ['traces', 'Observability'],
        ].map(([value, label]) => (
          <button key={value}
            className={tab === value ? 'gw-choice chosen' : 'gw-choice'}
            aria-pressed={tab === value}
            onClick={() => setTab(value)}>
            {label}
          </button>
        ))}
      </div>

      <div className="ra-layout">

        <section className="gw-panel ra-controls">
          <h2><ShieldCheck size={18} /> Agent controls</h2>

          <label>Team
            <select value={teamId} disabled={busy}
              onChange={e => {
                const id = e.target.value
                void action(() => changeTeam(id))
              }}>
              {!teams.length && <option value="">No active teams</option>}
              {teams.map(t => (
                <option value={t.id} key={t.id}>{t.name}</option>
              ))}
            </select>
          </label>

          <label>Mock order
            <select value={orderId} disabled={busy}
              onChange={e => changeOrder(e.target.value)}>
              {!orders.length && <option value="">No orders</option>}
              {orders.map(o => (
                <option key={o.id} value={o.id}>
                  {o.id} - {o.product_name}
                </option>
              ))}
            </select>
          </label>

          <label>Model
            <select value={model} disabled={busy}
              onChange={e => setModel(e.target.value)}>
              <option value="auto">Auto routing</option>
              {providers.map(p => (
                <option key={p.name} value={p.model}>
                  {p.display_name || p.name}
                </option>
              ))}
            </select>
          </label>

          <div className="ra-policy">
            <small>Team routing policy</small>
            <strong>{team?.routing_policy || 'Not selected'}</strong>
            <Link to="/gateway">Configure routing</Link>
          </div>

          <div className="ra-tool-list">
            <h3>Available tools</h3>

            {['get_order', 'check_refund_eligibility', 'issue_refund'].map(name => (
              <div key={name}>
                <Wrench size={13} />
                <code>{name}</code>
              </div>
            ))}
          </div>

          <label className="gw-check">
            <input type="checkbox" checked={showTools}
              onChange={e => setShowTools(e.target.checked)} />
            Show tool execution
          </label>

          <button className="gw-primary ra-full"
            disabled={busy || !teamId || !orderId}
            onClick={() => void checkEligibility()}>
            <ShieldCheck size={14} />
            Check eligibility
          </button>

          <button className="gw-button ra-full"
            disabled={busy}
            onClick={() => void action(refreshOrders)}>
            <RefreshCw size={14} /> Refresh orders
          </button>

          <div className="ra-safety">
            Refunds require explicit confirmation.
            All transactions are mock database records.
          </div>
        </section>

        <div className="ra-main">

          {tab === 'conversation' && (
            <section className="gw-panel ra-chat">
              <div className="gw-panel-heading">
                <h2><Bot size={18} /> Conversation</h2>
                <small className="gw-muted">
                  {session ? session.id.slice(0, 8) : 'New session'}
                </small>
              </div>

              <div className="ra-messages">

                {!session?.messages?.length && (
                  <div className="ra-welcome">
                    <Bot size={35} />
                    <h3>Refund resolution agent</h3>
                    <p>
                      Select an order, check eligibility,
                      or ask about its refund status.
                    </p>
                  </div>
                )}

                {session?.messages?.map((item, index) => (
                  <div key={index}
                    className={`ra-message ${item.role === 'user' ? 'user' : 'assistant'}`}>
                    <div className="ra-avatar">
                      {item.role === 'user' ? 'You' : <Bot size={16} />}
                    </div>
                    <div className="ra-bubble">{item.content}</div>
                  </div>
                ))}

                {sending && (
                  <div className="ra-working">
                    <Activity size={16} />
                    Agent processing through the gateway...
                  </div>
                )}

                <div ref={chatBottom} />
              </div>

              {canConfirm && (
                <div className="ra-confirm">
                  <div>
                    <strong>Refund confirmation required</strong>
                    <p>
                      {orderId} - {money(last?.eligibility?.amount_inr ?? order?.amount_inr)}
                    </p>
                  </div>

                  <button className="gw-primary"
                    disabled={busy}
                    onClick={() => void confirmRefund()}>
                    Confirm mock refund
                  </button>
                </div>
              )}

              <form className="ra-composer"
                onSubmit={e => {
                  e.preventDefault()
                  void send(message)
                }}>
                <textarea rows={2}
                  maxLength={4000}
                  value={message}
                  placeholder="Ask about the selected order..."
                  disabled={busy}
                  onChange={e => setMessage(e.target.value)} />

                <button className="gw-primary"
                  disabled={busy || !teamId || !orderId || !message.trim()}>
                  <Send size={16} />
                  Send
                </button>
              </form>
            </section>
          )}

          {tab === 'sessions' && (
            <section className="gw-panel">
              <h2><History size={18} /> Conversation history</h2>

              {sessions.map(item => (
                <button key={item.id}
                  className="ra-session"
                  disabled={busy}
                  onClick={() => void openSession(item.id)}>
                  <div>
                    <strong>{item.order_id}</strong>
                    <small>{item.id}</small>
                    <small>{date(item.updated_at)}</small>
                  </div>
                  <span>{item.messages?.length ?? 0} messages</span>
                </button>
              ))}

              {!sessions.length && (
                <p className="gw-empty">No saved sessions for this team.</p>
              )}
            </section>
          )}

          {tab === 'refunds' && (
            <section className="gw-panel">
              <h2><Package size={18} /> Mock refund records</h2>

              <div className="gw-table">
                <table>
                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>Amount</th>
                      <th>Status</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {refunds.map(refund => (
                      <tr key={refund.id}>
                        <td>{refund.order_id}</td>
                        <td>{money(refund.amount_inr)}</td>
                        <td>{refund.status}</td>
                        <td>{date(refund.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {!refunds.length && (
                <p className="gw-empty">No mock refund records.</p>
              )}
            </section>
          )}

          {tab === 'traces' && (
            <section className="gw-panel">
              <div className="gw-panel-heading">
                <h2><Activity size={18} /> Gateway traces</h2>

                <button className="gw-button"
                  disabled={busy || !session}
                  onClick={() => void action(async () => {
                    if (session) setTraces(await getTraces(session))
                  })}>
                  <RefreshCw size={14} /> Refresh
                </button>
              </div>

              <p className="gw-muted">
                {traces.length} of {session?.trace_ids?.length ?? 0}
                {' '}session traces found in the recent trace store.
              </p>

              {traces.map(trace => (
                <div className="ra-trace" key={trace.request_id}>
                  <strong>{trace.provider || 'Unknown provider'}</strong>
                  <small>{trace.model}</small>
                  <code>{trace.request_id}</code>
                  <div className="ra-trace-metrics">
                    <span>{duration(trace.latency_ms)}</span>
                    <span>{Number(trace.input_tokens ?? 0) + Number(trace.output_tokens ?? 0)} tokens</span>
                    <span>{money(trace.cost_inr)}</span>
                    <span>{trace.fallback_count ?? 0} fallbacks</span>
                  </div>
                  <span className="gw-muted">{trace.status}</span>
                </div>
              ))}

              {!traces.length && (
                <p className="gw-empty">
                  Run the agent to generate traces.
                  Trace persistence is asynchronous.
                </p>
              )}
            </section>
          )}

          {showTools && tab === 'conversation' && (
            <section className="gw-panel">
              <h2><Wrench size={18} /> Tool execution</h2>

              {session?.tool_events?.map((event, index) => (
                <details className="ra-tool-event" key={index}>
                  <summary>
                    <Wrench size={14} />
                    <strong>{event.name}</strong>

                    <span className={`gw-status ${
                      event.result.success === false
                        || event.result.eligible === false
                        ? 'suspended'
                        : 'active'
                    }`}>
                      {event.result.success === false
                        ? 'Rejected'
                        : event.result.eligible === false
                          ? 'Not eligible'
                          : 'Executed'}
                    </span>
                  </summary>

                  <div className="ra-tool-data">
                    <small>Arguments</small>
                    <pre>{pretty(event.arguments)}</pre>
                    <small>Result</small>
                    <pre>{pretty(event.result)}</pre>
                    {event.trace_id && <code>{event.trace_id}</code>}
                  </div>
                </details>
              ))}

              {!session?.tool_events?.length && (
                <p className="gw-empty">No tools executed yet.</p>
              )}
            </section>
          )}

        </div>

        <div className="ra-side">

          <section className="gw-panel">
            <h2><Package size={18} /> Order details</h2>

            {order ? (
              <>
                <div className="ra-order-heading">
                  <div className="ra-order-icon">
                    <Package size={24} />
                  </div>
                  <div>
                    <strong>{order.id}</strong>
                    <p>{order.product_name}</p>
                  </div>
                </div>

                <dl className="ra-details">
                  <dt>Amount</dt>
                  <dd>{money(order.amount_inr)}</dd>
                  <dt>Order status</dt>
                  <dd>{order.status}</dd>
                  <dt>Payment</dt>
                  <dd>{order.payment_status}</dd>
                  <dt>Delivered</dt>
                  <dd>{date(order.delivered_at)}</dd>
                  <dt>Refundable flag</dt>
                  <dd>{order.refundable ? 'Yes' : 'No'}</dd>
                </dl>
              </>
            ) : (
              <p className="gw-empty">Select a mock order.</p>
            )}
          </section>

          <section className="gw-panel">
            <h2><ShieldCheck size={18} /> Refund status</h2>

            {recordedRefund ? (
              <div className="ra-refunded">
                <CheckCircle2 size={22} />
                <div>
                  <strong>Mock refund recorded</strong>
                  <p>{money(recordedRefund.amount_inr)}</p>
                  <small>{recordedRefund.status}</small>
                </div>
              </div>
            ) : latestEligibility ? (
              <>
                <span className={`gw-status ${latestEligibility.eligible ? 'active' : 'suspended'}`}>
                  {latestEligibility.eligible ? 'Eligible' : 'Not eligible'}
                </span>
                <p className="gw-muted">
                  {String(latestEligibility.reason ?? '')}
                </p>
              </>
            ) : (
              <p className="gw-muted">Eligibility has not been checked.</p>
            )}
          </section>

          <section className="gw-panel">
            <h2><Activity size={18} /> Last run metrics</h2>

            {last ? (
              <>
                <dl className="ra-details">
                  <dt>Latency</dt>
                  <dd>{duration(last.latency_ms)}</dd>

                  <dt>Recorded cost</dt>
                  <dd>{money(last.cost_inr)}</dd>

                  <dt>Tokens traced</dt>
                  <dd>{lastTraces.length ? lastTokens : 'Pending'}</dd>

                  <dt>Tool calls</dt>
                  <dd>{last.tool_events.length}</dd>

                  <dt>Gateway calls</dt>
                  <dd>{last.trace_ids.length}</dd>

                  <dt>Unknown cost calls</dt>
                  <dd>{last.unknown_cost_calls}</dd>

                  <dt>Fallbacks traced</dt>
                  <dd>
                    {lastTraces.length
                      ? lastTraces.reduce((sum, t) =>
                          sum + Number(t.fallback_count ?? 0), 0)
                      : 'Pending'}
                  </dd>
                </dl>

                <div className="ra-provider-label">
                  {last.providers?.map((provider, i) => (
                    <span key={i}>
                      {typeof provider === 'string'
                        ? provider
                        : JSON.stringify(provider)}
                    </span>
                  ))}
                </div>

                <button className="gw-button ra-full"
                  onClick={() => setTab('traces')}>
                  View session traces
                </button>
              </>
            ) : (
              <p className="gw-muted">Metrics appear after an agent run.</p>
            )}
          </section>
        </div>
      </div>

      <section className="gw-panel">
        <h2><ShieldCheck size={18} /> Test scenarios</h2>

        <div className="ra-scenarios">
          {currentScenarios.map(scenario => (
            <button key={scenario.title}
              className="ra-scenario"
              disabled={busy || !scenario.order}
              onClick={() => {
                if (scenario.order) {
                  changeOrder(scenario.order.id)
                  setTab('conversation')
                }
              }}>
              <strong>{scenario.title}</strong>
              <span>{scenario.description}</span>
              <small>{scenario.order?.id || 'No matching order'}</small>
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}