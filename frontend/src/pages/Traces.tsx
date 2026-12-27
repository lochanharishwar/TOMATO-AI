import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, RefreshCw, X } from 'lucide-react'

import { api, apiList, exportJSON, latency, money, providerLabel, query } from '../lib/api'
import type { Team, Trace } from '../lib/types'
import { Badge, Button, Empty, ErrorBox, Loading, PageHeader, Panel } from '../components/ui'

export default function Traces() {
  const [params, setParams] = useSearchParams()

  const [rows, setRows] = useState<Trace[]>([])
  const [teams, setTeams] = useState<Team[]>([])
  const [detail, setDetail] = useState<Trace | null>(null)

  const [team, setTeam] = useState('')
  const [provider, setProvider] = useState('')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState(params.get('search') ?? '')
  const [refresh, setRefresh] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const selected = params.get('trace')

  useEffect(() => {
    setSearch(params.get('search') ?? '')
  }, [params])

  useEffect(() => {
    let cancelled = false

    setLoading(true)
    setError('')

    const timer = setTimeout(() => {
      Promise.all([
        apiList<Trace>('/api/traces' + query({
          team_id: team, provider, status, search, limit: 100,
        })),
        apiList<Team>('/api/teams'),
      ]).then(([r, t]) => {
        if (!cancelled) {
          setRows(r)
          setTeams(t)
        }
      }).catch(err => {
        if (!cancelled) setError(err.message)
      }).finally(() => {
        if (!cancelled) setLoading(false)
      })
    }, 200)

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [team, provider, status, search, refresh])

  useEffect(() => {
    let cancelled = false
    setDetail(null)

    if (selected) {
      api<Trace>(`/api/traces/${encodeURIComponent(selected)}`)
        .then(value => {
          if (!cancelled) setDetail(value)
        })
        .catch(err => {
          if (!cancelled) setError(err.message)
        })
    }

    return () => { cancelled = true }
  }, [selected, refresh])

  return (
    <>
      <PageHeader
        title="Traces"
        subtitle="Inspect gateway requests, model usage, routing attempts and errors."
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
            <option value="unknown">Unknown</option>
          </select>
        </label>

        <label>Status
          <select value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option value="success">Success</option>
            <option value="error">Error</option>
          </select>
        </label>

        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Request ID or model" />

        <div className="toolbar-actions">
          <Button variant="outline" onClick={() => setRefresh(n => n + 1)}><RefreshCw size={16} /> Refresh</Button>
          <Button variant="outline" onClick={() => exportJSON(rows, 'tomato-traces.json')}><Download size={16} /> Export</Button>
        </div>
      </div>

      {error && <ErrorBox>{error}</ErrorBox>}

      <div className={`trace-layout ${selected ? 'has-detail' : ''}`}>
        <Panel title={`Requests (${rows.length})`}>
          {loading && !rows.length ? <Loading /> : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr><th>Request ID</th><th>Team</th><th>Provider</th><th>Latency</th><th>Tokens</th><th>Cost</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {rows.map(row => (
                    <tr
                      key={row.id}
                      className={`clickable ${selected === row.request_id ? 'selected-row' : ''}`}
                      tabIndex={0}
                      onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setParams({ trace: row.request_id, search }) } }}
                      onClick={() => setParams({ trace: row.request_id, search })}
                    >
                      <td className="mono" title={row.request_id}>{row.request_id.slice(0, 17)}...</td>
                      <td>{row.team_name ?? 'Unassigned'}</td>
                      <td>{providerLabel(row.provider)}</td>
                      <td>{latency(row.latency_ms)}</td>
                      <td>{row.input_tokens + row.output_tokens}</td>
                      <td>{money(row.cost_inr)}</td>
                      <td><Badge tone={row.status === 'error' ? 'danger' : 'success'}>{row.status_code}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!rows.length && <Empty>No matching traces.</Empty>}
            </div>
          )}
        </Panel>

        {selected && (
          <Panel title="Trace details" action={
            <Button variant="ghost" aria-label="Close trace details" onClick={() => setParams({ search })}>
              <X size={18} />
            </Button>
          }>
            {detail ? (
              <>
                <p className="mono break-word">{detail.request_id}</p>

                <div className="metric-list">
                  <div><span>Provider</span><strong>{providerLabel(detail.provider)}</strong></div>
                  <div><span>Model</span><strong>{detail.model}</strong></div>
                  <div><span>Routing</span><strong>{detail.routing_policy}</strong></div>
                  <div><span>Latency</span><strong>{latency(detail.latency_ms)}</strong></div>
                  <div><span>Time to first token</span><strong>{latency(detail.ttft_ms)}</strong></div>
                  <div><span>Overhead</span><strong>{latency(detail.gateway_overhead_ms)}</strong></div>
                  <div><span>Cost</span><strong>{money(detail.cost_inr)}</strong></div>
                  <div><span>PII redactions</span><strong>{detail.pii_redactions}</strong></div>
                  <div><span>Cache</span><strong>{detail.metadata.cache_status ?? '--'}</strong></div>
                  <div><span>Fallbacks</span><strong>{detail.fallback_count}</strong></div>
                </div>

                {detail.error_message && <ErrorBox>{detail.error_message}</ErrorBox>}

                <h3 className="section-title">Routing events</h3>

                {(detail.metadata.events ?? []).length
                  ? detail.metadata.events?.map((event, index) => (
                    <div className="event-row" key={index}>
                      <span className="event-dot" />
                      <div>
                        <strong>{String(event.event ?? 'Event')}</strong>
                        <pre>{JSON.stringify(event, null, 2)}</pre>
                      </div>
                    </div>
                  ))
                  : <Empty>No provider events.</Empty>}
              </>
            ) : <Loading />}
          </Panel>
        )}
      </div>
    </>
  )
}