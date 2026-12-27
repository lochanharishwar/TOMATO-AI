import { useEffect, useState } from 'react'
import {
  RefreshCw, Plus, KeyRound, ShieldCheck,
  Database, Network, Layers3, Copy, Trash2
} from 'lucide-react'
import { api } from '../lib/api'
import './gateway.css'

type Team = {
  id: string
  name: string
  status: 'active' | 'suspended'
  routing_policy: 'cheapest' | 'fastest' | 'quality'
  budget_inr: number
  spent_inr: number
  token_budget: number
  tokens_used: number
  rpm_limit: number
  blocked_topics: string[]
  pii_redaction: boolean
  cache_enabled: boolean
  cache_threshold: number
  cache_ttl: number
}

type Provider = {
  name: string
  display_name: string
  model: string
  enabled: boolean
  average_latency_ms: number | null
  input_cost_per_million_inr: number | null
  output_cost_per_million_inr: number | null
  timeout_seconds: number
  max_retries: number
  circuit_threshold: number
  cooldown_seconds: number
}

type TeamKey = {
  id: string
  team_id: string
  name: string
  key_prefix: string
  active: boolean
  last_used_at: string | null
  created_at: string
}

type CacheMetric = {
  team_id: string
  hits: number
  misses: number
  errors: number
  bypasses: number
}

type GatewayData = {
  teams: Team[]
  providers: Provider[]
  keys: TeamKey[]
  cache_metrics: CacheMetric[]
}

const endpoint = '/api/admin/gateway'

const policies = {
  cheapest: 'Lowest cost',
  fastest: 'Lowest latency',
  quality: 'Best quality',
}

const currency = (value: number) =>
  Number(value).toLocaleString('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 4,
  })

const number = (value: number) =>
  Number(value).toLocaleString('en-IN')

export default function Gateway() {
  const [data, setData] = useState<GatewayData | null>(null)
  const [selected, setSelected] = useState('')
  const [draft, setDraft] = useState<Team | null>(null)
  const [topics, setTopics] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('all')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [creating, setCreating] = useState(false)
  const [teamName, setTeamName] = useState('')
  const [initialBudget, setInitialBudget] = useState(100)
  const [keyName, setKeyName] = useState('')
  const [revealedKey, setRevealedKey] = useState('')

  function selectTeam(team: Team | undefined) {
    setSelected(team?.id ?? '')
    setDraft(team ? { ...team } : null)
    setTopics(team?.blocked_topics?.join(', ') ?? '')
    setRevealedKey('')
  }

  async function load(preferred?: string) {
    const result = await api<GatewayData>(endpoint)
    setData(result)
    selectTeam(
      result.teams.find(t => t.id === (preferred ?? selected))
      ?? result.teams[0]
    )
  }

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

  useEffect(() => {
    void action(() => load())
  }, [])

  function update<K extends keyof Team>(key: K, value: Team[K]) {
    setDraft(previous =>
      previous ? { ...previous, [key]: value } : previous
    )
  }

  async function createTeam() {
    await action(async () => {
      const result = await api<{
        team_id: string
        api_key: string
      }>('/api/teams', {
        method: 'POST',
        body: JSON.stringify({
          name: teamName.trim(),
          budget_inr: initialBudget,
          rpm: 60,
        }),
      })

      await load(result.team_id)
      setRevealedKey(result.api_key)
      setCreating(false)
      setTeamName('')
      setNotice('Team created. Copy its API key before leaving.')
    })
  }

  async function save() {
    if (!draft) return
    await action(async () => {
      await api(`${endpoint}/teams/${draft.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          routing_policy: draft.routing_policy,
          status: draft.status,
          budget_inr: draft.budget_inr,
          token_budget: draft.token_budget,
          rpm_limit: draft.rpm_limit,
          blocked_topics: topics.split(',')
            .map(t => t.trim()).filter(Boolean),
          cache_enabled: draft.cache_enabled,
          cache_threshold: draft.cache_threshold,
          cache_ttl: draft.cache_ttl,
        }),
      })

      await load(draft.id)
      setNotice('Configuration saved successfully.')
    })
  }

  async function issueKey() {
    if (!selected || !keyName.trim()) return
    await action(async () => {
      const result = await api<{ api_key: string }>(
        `${endpoint}/teams/${selected}/keys`,
        {
          method: 'POST',
          body: JSON.stringify({ name: keyName.trim() }),
        }
      )

      await load(selected)
      setRevealedKey(result.api_key)
      setKeyName('')
      setNotice('API key generated.')
    })
  }

  async function revokeKey(key: TeamKey) {
    if (!window.confirm(`Revoke API key "${key.name}"?`)) return

    await action(async () => {
      await api(
        `${endpoint}/teams/${key.team_id}/keys/${key.id}/revoke`,
        { method: 'POST' }
      )
      await load(selected)
      setNotice('API key revoked.')
    })
  }

  async function purgeCache() {
    if (!selected || !window.confirm(
      'Clear all cached responses for this team?'
    )) return

    await action(async () => {
      const result = await api<{ deleted: number }>(
        `/api/teams/${selected}/cache`,
        { method: 'DELETE' }
      )
      setNotice(`${result.deleted} cache entries cleared.`)
    })
  }

  const visibleTeams = data?.teams.filter(team =>
    team.name.toLowerCase().includes(search.toLowerCase())
    && (status === 'all' || team.status === status)
  ) ?? []

  const teamKeys = data?.keys.filter(
    key => key.team_id === selected
  ) ?? []

  const metric = data?.cache_metrics.find(
    item => item.team_id === selected
  )

  const hits = Number(metric?.hits ?? 0)
  const misses = Number(metric?.misses ?? 0)
  const hitRate = hits + misses > 0
    ? (hits / (hits + misses)) * 100
    : null

  const budgetPercent = draft && Number(draft.budget_inr) > 0
    ? Math.min(100, Number(draft.spent_inr)
        / Number(draft.budget_inr) * 100)
    : 0

  return (
    <div className="gw-page">
      <header className="gw-heading">
        <div>
          <h1>Gateway &amp; Teams</h1>
          <p>Manage providers, routing, access and usage policies.</p>
        </div>
        <button className="gw-button" disabled={busy}
          onClick={() => void action(() => load())}>
          <RefreshCw size={15} /> Refresh
        </button>
      </header>

      {error && <div className="gw-message gw-error" role="alert">{error}</div>}
      {notice && <div className="gw-message gw-success" role="status">{notice}</div>}

      <div className="gw-metrics">
        {[
          ['Teams', number(data?.teams.length ?? 0)],
          ['Enabled providers', number(data?.providers.filter(p => p.enabled).length ?? 0)],
          ['Active keys', number(data?.keys.filter(k => k.active).length ?? 0)],
          ['Total spend', currency(data?.teams.reduce((sum, t) => sum + Number(t.spent_inr), 0) ?? 0)],
        ].map(([label, value]) =>
          <div className="gw-stat" key={label}>
            <span>{label}</span>
            <strong>{data ? value : 'Loading...'}</strong>
          </div>
        )}
      </div>

      <div className="gw-grid">
        <section className="gw-panel">
          <div className="gw-panel-heading">
            <h2><Layers3 size={18} /> Teams</h2>
            <button className="gw-primary" disabled={busy}
              onClick={() => setCreating(!creating)}>
              <Plus size={14} /> Create team
            </button>
          </div>

          {creating && (
            <form className="gw-form"
              onSubmit={e => {
                e.preventDefault()
                void createTeam()
              }}>
              <label>Team name
                <input required maxLength={100}
                  value={teamName}
                  onChange={e => setTeamName(e.target.value)}
                />
              </label>
              <label>Initial budget (INR)
                <input type="number" min={0} step="0.01"
                  value={initialBudget}
                  onChange={e => setInitialBudget(Number(e.target.value))}
                />
              </label>
              <button className="gw-primary" disabled={busy}>
                Create team and key
              </button>
            </form>
          )}

          <div className="gw-toolbar">
            <input placeholder="Search teams..."
              value={search}
              onChange={e => setSearch(e.target.value)} />
            <select value={status}
              onChange={e => setStatus(e.target.value)}>
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="suspended">Suspended</option>
            </select>
          </div>

          <div className="gw-table">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Spend / Budget</th>
                  <th>Policy</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {visibleTeams.map(team => (
                  <tr key={team.id}
                    className={selected === team.id ? 'gw-selected' : ''}>
                    <td>
                      <button className="gw-team-link" disabled={busy}
                        onClick={() => selectTeam(team)}>
                        {team.name}
                      </button>
                    </td>
                    <td>{currency(team.spent_inr)} / {currency(team.budget_inr)}</td>
                    <td>{policies[team.routing_policy]}</td>
                    <td><span className={`gw-status ${team.status}`}>
                      {team.status}
                    </span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!visibleTeams.length && <p className="gw-empty">No teams found.</p>}
          </div>
        </section>

        <section className="gw-panel">
          <div className="gw-panel-heading">
            <h2><Database size={18} /> Providers</h2>
          </div>
          {data?.providers.map(provider => (
            <div className="gw-provider" key={provider.name}>
              <div className="gw-provider-top">
                <div>
                  <strong>{provider.display_name || provider.name}</strong>
                  <p>{provider.model}</p>
                </div>
                <span className={`gw-status ${provider.enabled ? 'active' : 'suspended'}`}>
                  {provider.enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <div className="gw-provider-details">
                <span>Recorded latency <b>{provider.average_latency_ms == null ? 'N/A' : `${Math.round(provider.average_latency_ms)} ms`}</b></span>
                <span>Input / 1M <b>{provider.input_cost_per_million_inr == null ? 'N/A' : currency(provider.input_cost_per_million_inr)}</b></span>
                <span>Output / 1M <b>{provider.output_cost_per_million_inr == null ? 'N/A' : currency(provider.output_cost_per_million_inr)}</b></span>
                <span>Timeout <b>{provider.timeout_seconds}s</b></span>
                <span>Retries <b>{provider.max_retries}</b></span>
                <span>Cooldown <b>{provider.cooldown_seconds}s</b></span>
              </div>
            </div>
          ))}
          <p className="gw-muted">Provider configuration, not a live health probe.</p>
        </section>
      </div>

      {draft && (
        <>
          <div className="gw-selection">
            <div>
              <small>SELECTED TEAM</small>
              <h2>{draft.name}</h2>
            </div>
            <button className="gw-primary" disabled={busy}
              onClick={() => void save()}>
              Save configuration
            </button>
          </div>

          <div className="gw-three">
            <section className="gw-panel">
              <h2><Network size={18} /> Routing &amp; access</h2>

              <label>Routing policy</label>
              <div className="gw-policy">
                {(['quality', 'cheapest', 'fastest'] as const).map(policy =>
                  <button key={policy}
                    className={draft.routing_policy === policy
                      ? 'gw-choice chosen' : 'gw-choice'}
                    onClick={() => update('routing_policy', policy)}>
                    {policies[policy]}
                  </button>
                )}
              </div>

              <label>Team status
                <select value={draft.status}
                  onChange={e =>
                    update('status', e.target.value as Team['status'])
                  }>
                  <option value="active">Active</option>
                  <option value="suspended">Suspended</option>
                </select>
              </label>

              <p className="gw-muted">
                Gateway fallback, retries and circuit breakers remain automatic.
              </p>
            </section>

            <section className="gw-panel">
              <h2><ShieldCheck size={18} /> Guardrails</h2>

              <div className="gw-verified">PII redaction enforced</div>
              <p className="gw-muted">Phone, email, Aadhaar and PAN.</p>

              <label>Blocked topics
                <textarea rows={4} value={topics}
                  placeholder="Comma-separated topics"
                  onChange={e => setTopics(e.target.value)} />
              </label>

              <div className="gw-verified">JSON schema validation supported</div>
            </section>

            <section className="gw-panel">
              <h2><Database size={18} /> Semantic cache</h2>

              <label className="gw-check">
                <input type="checkbox"
                  checked={draft.cache_enabled}
                  onChange={e => update('cache_enabled', e.target.checked)}
                />
                Enable semantic cache
              </label>

              <label>Similarity threshold: {Number(draft.cache_threshold).toFixed(2)}
                <input type="range" min="0.50" max="1.00" step="0.01"
                  value={draft.cache_threshold}
                  onChange={e => update('cache_threshold', Number(e.target.value))}
                />
              </label>

              <label>TTL (seconds)
                <input type="number" min={1} max={86400}
                  value={draft.cache_ttl}
                  onChange={e => update('cache_ttl', Number(e.target.value))}
                />
              </label>

              <div className="gw-cache-info">
                <span>Hit rate <strong>{hitRate === null ? 'No data' : `${hitRate.toFixed(1)}%`}</strong></span>
                <span>Hits <strong>{hits}</strong></span>
                <span>Misses <strong>{misses}</strong></span>
              </div>

              <button className="gw-button" disabled={busy}
                onClick={() => void purgeCache()}>
                <Trash2 size={14} /> Clear team cache
              </button>
            </section>
          </div>

          <div className="gw-grid">
            <section className="gw-panel">
              <h2>Usage &amp; budgets</h2>
              <div className="gw-spend">
                <strong>{currency(draft.spent_inr)}</strong>
                <span>of {currency(draft.budget_inr)}</span>
              </div>
              <div className="gw-progress">
                <div style={{ width: `${budgetPercent}%` }} />
              </div>
              <p className="gw-muted">
                {number(draft.tokens_used)} provider tokens recorded
              </p>

              <div className="gw-form-grid">
                <label>Budget (INR)
                  <input type="number" min={0} step="0.01"
                    value={draft.budget_inr}
                    onChange={e => update('budget_inr', Number(e.target.value))}
                  />
                </label>
                <label>Token budget
                  <input type="number" min={0}
                    value={draft.token_budget}
                    onChange={e => update('token_budget', Number(e.target.value))}
                  />
                </label>
                <label>Requests per minute
                  <input type="number" min={1} max={10000}
                    value={draft.rpm_limit}
                    onChange={e => update('rpm_limit', Number(e.target.value))}
                  />
                </label>
              </div>
            </section>

            <section className="gw-panel">
              <h2><KeyRound size={18} /> API keys</h2>

              <form className="gw-toolbar"
                onSubmit={e => {
                  e.preventDefault()
                  void issueKey()
                }}>
                <input required value={keyName}
                  placeholder="New key name"
                  onChange={e => setKeyName(e.target.value)}
                />
                <button className="gw-primary" disabled={busy}>
                  <Plus size={14} /> Generate
                </button>
              </form>

              {revealedKey && (
                <div className="gw-secret">
                  <strong>Copy your new API key</strong>
                  <code>{revealedKey}</code>
                  <p>This key will not be shown again.</p>
                  <div className="gw-toolbar">
                    <button className="gw-button"
                      onClick={() => {
                        void navigator.clipboard.writeText(revealedKey)
                          .then(() => setNotice('API key copied.'))
                          .catch(() => setError('Clipboard unavailable. Copy manually.'))
                      }}>
                      <Copy size={14} /> Copy
                    </button>
                    <button className="gw-button"
                      onClick={() => setRevealedKey('')}>
                      Dismiss
                    </button>
                  </div>
                </div>
              )}

              <div className="gw-table">
                <table>
                  <thead>
                    <tr>
                      <th>Name / Prefix</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {teamKeys.map(key => (
                      <tr key={key.id}>
                        <td>{key.name}<small>{key.key_prefix}...</small></td>
                        <td>
                          <span className={`gw-status ${key.active ? 'active' : 'suspended'}`}>
                            {key.active ? 'Active' : 'Revoked'}
                          </span>
                        </td>
                        <td>
                          <button className="gw-button" disabled={busy || !key.active}
                            onClick={() => void revokeKey(key)}>
                            Revoke
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!teamKeys.length && <p className="gw-empty">No API keys.</p>}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  )
}