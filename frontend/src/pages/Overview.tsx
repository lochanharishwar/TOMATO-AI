import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import {
  Activity,
  ArrowRight,
  Database,
  Download,
  Layers3,
  Play,
  RefreshCw,
  ShieldCheck,
  Wallet,
  Zap,
} from 'lucide-react'

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import {
  api, apiList, count, exportJSON,
  latency, money, providerLabel, query,
} from '../lib/api'

import type {
  Overview as OverviewData,
  PipelineHealth,
  Team,
  Trace,
} from '../lib/types'

import {
  Badge, Button, Empty, ErrorBox,
  Loading, PageHeader, Panel,
} from '../components/ui'

const colors = [
  '#CA382C',
  '#697BA3',
  '#44876C',
  '#C6BEB2',
]

export default function Overview() {
  const navigate = useNavigate()

  const [data, setData] = useState<OverviewData | null>(null)
  const [previous, setPrevious] = useState<OverviewData | null>(null)
  const [teams, setTeams] = useState<Team[]>([])
  const [traces, setTraces] = useState<Trace[]>([])
  const [health, setHealth] = useState<PipelineHealth | null>(null)

  const [team, setTeam] = useState('')
  const [provider, setProvider] = useState('')
  const [hours, setHours] = useState(168)
  const [compare, setCompare] = useState(false)
  const [costMode, setCostMode] = useState<'cost' | 'tokens'>('cost')
  const [refresh, setRefresh] = useState(0)

  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false

    const filters = { team_id: team, provider, hours }

    setLoading(true)
    setError('')

    Promise.all([
      api<OverviewData>('/api/analytics/overview' + query(filters)),
      apiList<Team>('/api/teams'),
      apiList<Trace>('/api/traces' + query({ ...filters, limit: 6 })),
      api<PipelineHealth>('/api/observability/health'),
      compare
        ? api<OverviewData>(
            '/api/analytics/overview' +
            query({ ...filters, offset_hours: hours }),
          )
        : Promise.resolve(null),
    ]).then(([overview, teamList, traceList, pipeline, prior]) => {
      if (cancelled) return
      setData(overview)
      setTeams(teamList)
      setTraces(traceList)
      setHealth(pipeline)
      setPrevious(prior)
    }).catch(err => {
      if (!cancelled) setError(err.message)
    }).finally(() => {
      if (!cancelled) setLoading(false)
    })

    return () => { cancelled = true }
  }, [team, provider, hours, compare, refresh])

  const fallbackRate = data?.total_requests
    ? data.fallback_requests / data.total_requests * 100
    : 0

  const input = Number(data?.input_tokens ?? 0)
  const output = Number(data?.output_tokens ?? 0)
  const tokenTotal = input + output
  const inputPercent = tokenTotal ? input / tokenTotal * 100 : 0

  const kpis = data ? [
    {
      title: 'Total requests',
      value: count(data.total_requests),
      current: data.total_requests,
      prior: previous?.total_requests,
      icon: Layers3,
      color: 'red',
      lower: false,
    },
    {
      title: 'Latency (p95)',
      value: latency(data.p95_latency_ms),
      current: Number(data.p95_latency_ms),
      prior: previous ? Number(previous.p95_latency_ms) : undefined,
      icon: Zap,
      color: 'purple',
      lower: true,
    },
    {
      title: 'Total tokens',
      value: count(data.total_tokens),
      current: Number(data.total_tokens),
      prior: previous ? Number(previous.total_tokens) : undefined,
      icon: Database,
      color: 'blue',
      lower: false,
    },
    {
      title: 'Total cost',
      value: money(data.spend_inr),
      current: Number(data.spend_inr),
      prior: previous ? Number(previous.spend_inr) : undefined,
      icon: Wallet,
      color: 'orange',
      lower: true,
    },
    {
      title: 'Fallback rate',
      value: `${fallbackRate.toFixed(1)}%`,
      current: fallbackRate,
      prior: previous?.total_requests
        ? previous.fallback_requests / previous.total_requests * 100
        : undefined,
      icon: ShieldCheck,
      color: 'blue',
      lower: true,
    },
    {
      title: 'Cache hit rate',
      value: `${Number(data.cache_hit_rate).toFixed(1)}%`,
      current: Number(data.cache_hit_rate),
      prior: previous ? Number(previous.cache_hit_rate) : undefined,
      icon: Layers3,
      color: 'purple',
      lower: false,
    },
  ] : []

  const chartData = (data?.timeline ?? []).map(item => ({
    ...item,
    label: new Date(item.timestamp).toLocaleDateString('en-IN', {
      day: 'numeric', month: 'short',
      ...(hours <= 48 ? { hour: '2-digit' } : {}),
    }),
    spend_inr: Number(item.spend_inr),
    total_tokens: Number(item.total_tokens),
  }))

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Platform health, usage and performance across teams, models and the AI gateway."
      />

      <div className="toolbar">
        <label>Team
          <select value={team} onChange={e => setTeam(e.target.value)}>
            <option value="">All teams</option>
            {teams.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>

        <label>Provider
          <select value={provider} onChange={e => setProvider(e.target.value)}>
            <option value="">All providers</option>
            <option value="gemini">Gemini</option>
            <option value="groq">Groq</option>
            <option value="cache">Cache</option>
          </select>
        </label>

        <label>Time range
          <select value={hours} onChange={e => setHours(Number(e.target.value))}>
            <option value={24}>Last 24 hours</option>
            <option value={168}>Last 7 days</option>
            <option value={720}>Last 30 days</option>
          </select>
        </label>

        <div className="toolbar-actions">
          <label className="switch-label">
            <input
              type="checkbox"
              role="switch"
              checked={compare}
              onChange={e => setCompare(e.target.checked)}
            />
            Compare
          </label>

          <Button variant="outline" disabled={loading} aria-label="Refresh overview" title="Refresh overview" onClick={() => setRefresh(n => n + 1)}>
            <RefreshCw size={15} />
          </Button>

          <Button
            variant="outline"
            disabled={!data}
            onClick={() => exportJSON(data, 'tomato-overview.json')}
          >
            <Download size={15} /> Export
          </Button>

          <Button onClick={() => navigate('/playground')}>
            <Play size={15} /> New request
          </Button>
        </div>
      </div>

      {error && <ErrorBox>{error}</ErrorBox>}
      {loading && !data && <Loading />}

      {data && (
        <>
          <div className="kpi-grid" aria-busy={loading}>
            {kpis.map(({ title, value, current, prior, icon: Icon, color, lower }) => {
              const change = prior
                ? (current - prior) / Math.abs(prior) * 100
                : undefined

              return (
                <div className="kpi-card" key={title}>
                  <div className="kpi-label">
                    <span>{title}</span>
                    <div className={`kpi-icon icon-${color}`}><Icon size={15} strokeWidth={1.8} /></div>
                  </div>

                  <div className="kpi-content">
                    <strong>{value}</strong>

                    {compare && change !== undefined && (
                      <small className={(lower ? change <= 0 : change >= 0) ? 'positive' : 'negative'}>
                        {change >= 0 ? '+' : ''}{change.toFixed(1)}%
                      </small>
                    )}
                  </div>
                </div>
              )
            })}
          </div>

          <div className="dashboard-grid dashboard-top">
            <Panel title="Request volume">
              <p className="muted">Requests processed over the selected period.</p>

              <div className="chart">
                {chartData.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData}>
                      <CartesianGrid vertical={false} stroke="#e5e4df" strokeDasharray="3 3" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                      <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
                      <Tooltip />
                      <Area type="monotone" dataKey="requests" name="Requests" stroke="#CA382C" strokeWidth={2} fill="#FBECE8" isAnimationActive={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : <Empty>No requests in this period.</Empty>}
              </div>
            </Panel>

            <Panel title="Requests by provider">
              <div className="provider-chart">
                <div className="donut">
                  {data.providers.length ? (
                    <>
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={data.providers}
                            dataKey="requests"
                            nameKey="provider"
                            innerRadius={43}
                            outerRadius={65}
                            paddingAngle={2}
                            stroke="none"
                            isAnimationActive={false}
                          >
                            {data.providers.map((p, i) => (
                              <Cell key={p.provider} fill={colors[i % colors.length]} />
                            ))}
                          </Pie>
                          <Tooltip />
                        </PieChart>
                      </ResponsiveContainer>
                      <div className="donut-center">
                        <strong>{count(data.total_requests)}</strong>
                        <span>Requests</span>
                      </div>
                    </>
                  ) : <Empty>No traffic</Empty>}
                </div>

                <div className="provider-legend">
                  {data.providers.map((p, index) => (
                    <div key={p.provider}>
                      <i style={{ background: colors[index % colors.length] }} />
                      <span>{providerLabel(p.provider)}</span>
                      <strong>{data.total_requests ? (p.requests / data.total_requests * 100).toFixed(1) : '0'}%</strong>
                    </div>
                  ))}
                </div>
              </div>
            </Panel>

            <Panel title="Platform health" action={
              <Badge tone={health && health.errors === 0 && health.dropped === 0 ? 'success' : 'warning'}>
                {health ? 'Connected' : 'Unavailable'}
              </Badge>
            }>
              <div className="metric-list">
                <div><span>Trace queue</span><strong>{health?.local_queue_size ?? '--'}</strong></div>
                <div><span>Published traces</span><strong>{health?.published ?? '--'}</strong></div>
                <div><span>Persisted traces</span><strong>{health?.persisted ?? '--'}</strong></div>
                <div><span>Pipeline errors</span><strong>{health?.errors ?? '--'}</strong></div>
                <div><span>Dropped traces</span><strong>{health?.dropped ?? '--'}</strong></div>
              </div>
            </Panel>
          </div>

          <div className="dashboard-grid dashboard-middle">
            <Panel title="Cost & token usage">
              <div className="segmented">
                <button className={costMode === 'cost' ? 'selected' : ''} aria-pressed={costMode === 'cost'} onClick={() => setCostMode('cost')}>Cost</button>
                <button className={costMode === 'tokens' ? 'selected' : ''} aria-pressed={costMode === 'tokens'} onClick={() => setCostMode('tokens')}>Tokens</button>
              </div>

              <div className="chart small-chart">
                {chartData.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid vertical={false} stroke="#e5e4df" strokeDasharray="3 3" />
                      <XAxis dataKey="label" tick={{ fontSize: 10 }} tickLine={false} axisLine={false} />
                      <YAxis tick={{ fontSize: 10 }} tickLine={false} axisLine={false} />
                      <Tooltip />
                      <Bar dataKey={costMode === 'cost' ? 'spend_inr' : 'total_tokens'} fill="#CA382C" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <Empty>No usage data.</Empty>}
              </div>
            </Panel>

            <Panel title="Routing & resilience">
              <div className="metric-list">
                <div><span>Routing policy</span><strong>{teams.find(t => t.id === team)?.routing_policy ?? 'Per team'}</strong></div>
                <div><span>Fallback requests</span><strong>{data.fallback_requests}</strong></div>
                <div><span>Error rate</span><strong>{Number(data.error_rate).toFixed(1)}%</strong></div>
                <div><span>Gateway overhead p95</span><strong>{latency(data.p95_gateway_overhead_ms)}</strong></div>
                <div><span>PII redactions</span><strong>{data.pii_redactions}</strong></div>
              </div>
            </Panel>

            <Panel title="Cache insights">
              <div className="cache-display">
                <div className="cache-ring" style={{
                  background: `conic-gradient(#287b54 ${Number(data.cache_hit_rate)}%, #e5e4df 0)`,
                }}>
                  <div>{Number(data.cache_hit_rate).toFixed(1)}%</div>
                </div>
                <div className="metric-list">
                  <div><span>Hits</span><strong>{count(data.cache_hits)}</strong></div>
                  <div><span>Misses</span><strong>{count(Math.max(0, data.cache_eligible_requests - data.cache_hits))}</strong></div>
                  <div><span>Eligible</span><strong>{count(data.cache_eligible_requests)}</strong></div>
                </div>
              </div>
            </Panel>

            <Panel title="Token breakdown">
              <div className="token-bar">
                <span style={{ width: `${inputPercent}%` }} />
              </div>
              <div className="metric-list">
                <div><span>Input tokens</span><strong>{count(input)}</strong></div>
                <div><span>Output tokens</span><strong>{count(output)}</strong></div>
                <div><span>Total tokens</span><strong>{count(tokenTotal)}</strong></div>
              </div>
            </Panel>
          </div>

          <div className="dashboard-grid dashboard-bottom">
            <Panel title="Recent requests" action={
              <button className="text-button" onClick={() => navigate('/traces')}>
                View all <ArrowRight size={15} />
              </button>
            }>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr><th>Time</th><th>Team</th><th>Provider</th><th>Latency</th><th>Cost</th><th>Status</th></tr>
                  </thead>
                  <tbody>
                    {traces.map(trace => (
                      <tr key={trace.id} className="clickable" tabIndex={0} onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); navigate(`/traces?trace=${encodeURIComponent(trace.request_id)}`) } }} onClick={() => navigate(`/traces?trace=${encodeURIComponent(trace.request_id)}`)}>
                        <td className="mono">{new Date(trace.created_at).toLocaleTimeString('en-IN')}</td>
                        <td>{trace.team_name ?? 'Unassigned'}</td>
                        <td>{providerLabel(trace.provider)}</td>
                        <td>{latency(trace.latency_ms)}</td>
                        <td>{money(trace.cost_inr)}</td>
                        <td>
                          <Badge tone={trace.status === 'error' ? 'danger' : trace.fallback_count ? 'warning' : 'success'}>
                            {trace.status === 'error' ? 'Error' : trace.fallback_count ? 'Fallback' : 'Success'}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!traces.length && <Empty>No recent requests.</Empty>}
              </div>
            </Panel>

            <Panel title="Top teams by expenditure" action={<Activity size={17} />}>
              {data.teams.length ? data.teams.slice(0, 6).map(t => {
                const share = Number(data.spend_inr) > 0
                  ? Number(t.spend_inr) / Number(data.spend_inr) * 100
                  : 0

                return (
                  <div className="team-usage" key={t.team_id}>
                    <div><span>{t.name}</span><strong>{money(t.spend_inr)}</strong></div>
                    <div className="usage-bar"><span style={{ width: `${Math.min(100, share)}%` }} /></div>
                  </div>
                )
              }) : <Empty>No teams found.</Empty>}
            </Panel>
          </div>
        </>
      )}
    </>
  )
}