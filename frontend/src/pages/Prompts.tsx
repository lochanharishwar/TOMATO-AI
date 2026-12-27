import { useEffect, useState } from 'react'
import {
  Plus, RefreshCw, Play, FlaskConical,
  Database, History, Rocket, FileText,
  ChevronRight
} from 'lucide-react'

import { api } from '../lib/api'
import { versionFields, variableKind } from '../lib/prompt-contract'
import './gateway.css'
import './prompts.css'

type Team = {
  id: string
  name: string
}

type Prompt = {
  id: string
  team_id: string
  name: string
  description?: string
}

type Version = {
  id: string
  version: number
  system_prompt: string
  user_prompt: string
  configuration?: {
    temperature?: number
    max_tokens?: number
  }
  temperature?: number
  max_tokens?: number
  status: string
  created_at?: string
}

type Dataset = {
  id: string
  team_id: string
  name: string
  description?: string
  item_count?: number
}

type Item = {
  id: string
  input: unknown
  expected_output: unknown
}

type Comparison = {
  version: number
  model: string
  cases?: number
  accuracy: number
  average_latency_ms: number
  cost_inr: number
  errors: number
  unknown_cost_cases?: number
}

type CaseResult = {
  id: string
  version?: number
  model?: string
  requested_model?: string
  provider?: string
  score?: number
  passed?: boolean
  actual_output?: unknown
  latency_ms?: number
  cost_inr?: number
  error_message?: string
  gateway_request_id?: string
  accounting_known?: boolean
}

type Run = {
  id: string
  team_id: string
  dataset_id: string
  status: string
  created_at?: string
  completed_cases?: number
  total_cases?: number
  configuration?: {
    total_cases?: number
  }
  summary?: {
    comparisons?: Comparison[]
    total_cases?: number
    error?: string
  }
  results?: CaseResult[]
}

function list<T>(data: unknown, key: string): T[] {
  if (Array.isArray(data)) return data as T[]

  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>

    for (const name of [key, 'items', 'data', 'results']) {
      if (Array.isArray(record[name])) {
        return record[name] as T[]
      }
    }
  }

  throw new Error(`Unexpected ${key} API response`)
}

function display(value: unknown): string {
  return typeof value === 'string'
    ? value
    : JSON.stringify(value ?? null, null, 2)
}

function expectedValue(value: string): unknown {
  try {
    return JSON.parse(value)
  } catch {
    return value
  }
}

const money = (value?: number) =>
  value == null ? 'N/A' : `INR ${Number(value).toFixed(6)}`

const duration = (value?: number) =>
  value == null ? 'N/A' : `${Math.round(Number(value))} ms`

const activeRun = (status?: string) =>
  status === 'queued' || status === 'running'

export default function Prompts() {

  const [teams, setTeams] = useState<Team[]>([])
  const [teamId, setTeamId] = useState('')

  const [prompts, setPrompts] = useState<Prompt[]>([])
  const [promptId, setPromptId] = useState('')
  const [search, setSearch] = useState('')
  const [promptName, setPromptName] = useState('')
  const [promptDescription, setPromptDescription] = useState('')
  const [creatingPrompt, setCreatingPrompt] = useState(false)

  const [versions, setVersions] = useState<Version[]>([])
  const [versionId, setVersionId] = useState('')
  const [systemPrompt, setSystemPrompt] = useState('')
  const [userPrompt, setUserPrompt] = useState('')
  const [temperature, setTemperature] = useState(0.2)
  const [maxTokens, setMaxTokens] = useState(512)

  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [datasetId, setDatasetId] = useState('')
  const [datasetName, setDatasetName] = useState('')
  const [creatingDataset, setCreatingDataset] = useState(false)
  const [items, setItems] = useState<Item[]>([])
  const [caseInput, setCaseInput] = useState('{}')
  const [expectedOutput, setExpectedOutput] = useState('')

  const [versionA, setVersionA] = useState('')
  const [versionB, setVersionB] = useState('')
  const [runs, setRuns] = useState<Run[]>([])
  const [run, setRun] = useState<Run | null>(null)

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState('studio')

  const prompt = prompts.find(p => p.id === promptId)
  const version = versions.find(v => v.id === versionId)
  const production = versions.find(v => v.status === 'production')

  const variableNames = Array.from(new Set(
    Array.from(
      `${systemPrompt}\n${userPrompt}`.matchAll(
        /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g
      )
    ).map(match => match[1])
  ))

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

  function editVersion(selected?: Version) {
    setVersionId(selected?.id ?? '')
    setSystemPrompt(selected?.system_prompt ?? '')
    setUserPrompt(selected?.user_prompt ?? '')
    setTemperature(
      selected?.configuration?.temperature
      ?? selected?.temperature
      ?? 0.2
    )
    setMaxTokens(
      selected?.configuration?.max_tokens
      ?? selected?.max_tokens
      ?? 512
    )
  }

  async function loadPrompt(id: string, preferred?: string) {
    setPromptId(id)

    if (!id) {
      setVersions([])
      editVersion()
      setVersionA('')
      setVersionB('')
      return
    }

    const result = list<Version>(
      await api(`/api/prompts/${id}/versions`),
      'versions'
    ).sort((a, b) => a.version - b.version)

    setVersions(result)

    editVersion(
      result.find(v => v.id === preferred)
      ?? result[result.length - 1]
    )

    setVersionA(result[0]?.id ?? '')
    setVersionB(
      result.length > 1
        ? result[result.length - 1].id
        : ''
    )
  }

  async function loadDataset(id: string) {
    setDatasetId(id)

    if (!id) {
      setItems([])
      return
    }

    const result = list<Item>(
      await api(`/api/datasets/${id}/items`),
      'items'
    )

    setItems(result)
  }

  async function loadRun(id: string) {
    setRun(await api<Run>(`/api/evals/runs/${id}`))
  }

  async function loadTeam(
    id: string,
    preferredPrompt?: string,
    preferredDataset?: string
  ) {
    setTeamId(id)
    setRun(null)

    if (!id) {
      setPrompts([])
      setDatasets([])
      setRuns([])
      await loadPrompt('')
      await loadDataset('')
      return
    }

    const query = `?team_id=${encodeURIComponent(id)}`

    const [p, d, r] = await Promise.all([
      api(`/api/prompts${query}`),
      api(`/api/datasets${query}`),
      api(`/api/evals/runs${query}`),
    ])

    const teamPrompts = list<Prompt>(p, 'prompts')
      .filter(item => !item.team_id || item.team_id === id)

    const teamDatasets = list<Dataset>(d, 'datasets')
      .filter(item => !item.team_id || item.team_id === id)

    const teamRuns = list<Run>(r, 'runs')
      .filter(item => !item.team_id || item.team_id === id)

    setPrompts(teamPrompts)
    setDatasets(teamDatasets)
    setRuns(teamRuns)

    await Promise.all([
      loadPrompt(
        teamPrompts.find(p => p.id === preferredPrompt)?.id
        ?? teamPrompts[0]?.id
        ?? ''
      ),
      loadDataset(
        teamDatasets.find(d => d.id === preferredDataset)?.id
        ?? teamDatasets[0]?.id
        ?? ''
      ),
    ])

    if (teamRuns.length) {
      await loadRun(teamRuns[0].id)
    }
  }

  async function initialize() {
    const result = await api<{ teams: Team[] }>(
      '/api/admin/gateway'
    )
    setTeams(result.teams)
    await loadTeam(teamId || result.teams[0]?.id || '')
  }

  useEffect(() => {
    void action(initialize)
  }, [])

  useEffect(() => {
    const id = run?.id

    if (!id || !activeRun(run?.status)) return

    let stopped = false
    let timer: ReturnType<typeof setTimeout>

    async function poll() {
      try {
        const detail = await api<Run>(`/api/evals/runs/${id}`)

        if (stopped) return

        setRun(detail)

        setRuns(previous =>
          previous.map(item =>
            item.id === detail.id
              ? { ...item, ...detail }
              : item
          )
        )

        if (activeRun(detail.status)) {
          timer = setTimeout(() => void poll(), 2000)
        }
      } catch (err) {
        if (!stopped) {
          setError(err instanceof Error ? err.message : String(err))
          timer = setTimeout(() => void poll(), 5000)
        }
      }
    }

    timer = setTimeout(() => void poll(), 2000)

    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [run?.id, run?.status])

  async function createPrompt() {
    await action(async () => {
      const result = await api<{ id: string }>('/api/prompts', {
        method: 'POST',
        body: JSON.stringify({
          team_id: teamId,
          name: promptName.trim(),
          description: promptDescription.trim(),
        }),
      })

      setCreatingPrompt(false)
      setPromptName('')
      setPromptDescription('')

      await loadTeam(teamId, result.id, datasetId)
      setNotice('Prompt created.')
    })
  }

  async function saveVersion() {
    await action(async () => {

      const body: Record<string, unknown> = {
        system_prompt: systemPrompt,
        user_prompt: userPrompt,
      }

      if (versionFields.includes('temperature')) {
        body.temperature = temperature
      }

      if (versionFields.includes('max_tokens')) {
        body.max_tokens = maxTokens
      }

      if (versionFields.includes('configuration')) {
        body.configuration = {
          temperature,
          max_tokens: maxTokens,
        }
      }

      if (versionFields.includes('variables')) {
        body.variables = variableKind === 'array'
          ? variableNames
          : Object.fromEntries(variableNames.map(name => [name, '']))
      }

      const created = await api<{ id: string }>(
        `/api/prompts/${promptId}/versions`,
        {
          method: 'POST',
          body: JSON.stringify(body),
        }
      )

      await loadPrompt(promptId, created.id)
      setNotice('New prompt version saved. Existing versions are unchanged.')
    })
  }

  async function promote() {
    if (!version) return

    if (!window.confirm(
      `Promote version ${version.version} to production?`
    )) return

    await action(async () => {
      await api(
        `/api/prompts/${promptId}/versions/${version.version}/promote`,
        {
          method: 'POST',
          body: '{}',
        }
      )

      await loadPrompt(promptId, version.id)

      setNotice(`Version ${version.version} promoted without deployment.`)
    })
  }

  async function createDataset() {
    await action(async () => {
      const result = await api<{ id: string }>('/api/datasets', {
        method: 'POST',
        body: JSON.stringify({
          team_id: teamId,
          name: datasetName.trim(),
          description: '',
        }),
      })

      setDatasetName('')
      setCreatingDataset(false)

      await loadTeam(teamId, promptId, result.id)
      setNotice('Dataset created.')
    })
  }

  async function addCase() {
    await action(async () => {
      const input = JSON.parse(caseInput)

      if (!input || typeof input !== 'object' || Array.isArray(input)) {
        throw new Error('Case input must be a JSON object.')
      }

      await api(`/api/datasets/${datasetId}/items`, {
        method: 'POST',
        body: JSON.stringify({
          input,
          expected_output: expectedValue(expectedOutput),
        }),
      })

      await loadDataset(datasetId)
      setExpectedOutput('')
      setNotice('Evaluation case added.')
    })
  }

  async function startRun() {
    if (versionA === versionB) return

    const cases = items.length * 4

    if (!window.confirm(
      `Run ${cases} evaluation cases across two versions and two models? This consumes provider tokens.`
    )) return

    await action(async () => {
      const created = await api<Run>('/api/evals/runs', {
        method: 'POST',
        body: JSON.stringify({
          dataset_id: datasetId,
          prompt_version_ids: [versionA, versionB],
        }),
      })

      setRuns(previous => [created, ...previous])
      setRun(created)
      setTab('evaluations')
      await loadRun(created.id)

      setNotice('Evaluation submitted to the background worker.')
    })
  }

  const comparisons = run?.summary?.comparisons ?? []

  const totalCases =
    run?.total_cases
    ?? run?.configuration?.total_cases
    ?? run?.summary?.total_cases

  const completedCases = run?.completed_cases
    ?? run?.results?.length
    ?? 0

  const progress = totalCases && totalCases > 0
    ? Math.min(100, completedCases / totalCases * 100)
    : null

  return (
    <div className="gw-page">
      <header className="gw-heading">
        <div>
          <h1>Prompts &amp; Evals</h1>
          <p>Build, version and evaluate prompts before production.</p>
        </div>

        <div className="pe-heading-actions">
          <select value={teamId} disabled={busy}
            onChange={e => {
              const id = e.target.value
              void action(() => loadTeam(id))
            }}>
            {!teams.length && <option value="">No teams</option>}
            {teams.map(team =>
              <option key={team.id} value={team.id}>{team.name}</option>
            )}
          </select>

          <button className="gw-button" disabled={busy}
            onClick={() => void action(() =>
              loadTeam(teamId, promptId, datasetId)
            )}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </header>

      {error && <div className="gw-message gw-error" role="alert">{error}</div>}
      {notice && <div className="gw-message gw-success" role="status">{notice}</div>}

      <div className="pe-tabs">
        {[
          ['studio', 'Prompt Studio'],
          ['datasets', 'Datasets'],
          ['evaluations', 'Evaluations'],
        ].map(([value, label]) =>
          <button key={value}
            className={tab === value ? 'gw-choice chosen' : 'gw-choice'}
            aria-pressed={tab === value}
            onClick={() => setTab(value)}>
            {label}
          </button>
        )}
      </div>

      {!teams.length && (
        <section className="gw-panel">
          <p>Create a team in Gateway &amp; Teams to begin.</p>
        </section>
      )}

      {tab === 'studio' && (
        <div className="pe-studio">

          <section className="gw-panel pe-registry">
            <div className="gw-panel-heading">
              <h2><FileText size={17} /> Prompts</h2>
              <button className="gw-primary"
                disabled={busy || !teamId}
                onClick={() => setCreatingPrompt(!creatingPrompt)}>
                <Plus size={15} />
              </button>
            </div>

            <input value={search} placeholder="Search prompts..."
              onChange={e => setSearch(e.target.value)} />

            {creatingPrompt && (
              <form className="gw-form"
                onSubmit={e => {
                  e.preventDefault()
                  void createPrompt()
                }}>
                <label>Name
                  <input required value={promptName}
                    onChange={e => setPromptName(e.target.value)} />
                </label>
                <label>Description
                  <textarea rows={3} value={promptDescription}
                    onChange={e => setPromptDescription(e.target.value)} />
                </label>
                <button className="gw-primary" disabled={busy}>
                  Create prompt
                </button>
              </form>
            )}

            <div className="pe-prompt-list">
              {prompts.filter(p =>
                p.name.toLowerCase().includes(search.toLowerCase())
              ).map(p =>
                <button key={p.id}
                  className={p.id === promptId
                    ? 'pe-prompt selected'
                    : 'pe-prompt'}
                  disabled={busy}
                  onClick={() => void action(() => loadPrompt(p.id))}>
                  <div>
                    <strong>{p.name}</strong>
                    <small>{p.description || 'Prompt registry'}</small>
                  </div>
                  <ChevronRight size={14} />
                </button>
              )}

              {!prompts.length && (
                <p className="gw-empty">No prompts yet.</p>
              )}
            </div>
          </section>

          <section className="gw-panel pe-editor">
            <div className="gw-panel-heading">
              <div>
                <h2>{prompt?.name || 'Prompt editor'}</h2>
                <p className="gw-muted">
                  {production
                    ? `Production: v${production.version}`
                    : 'No production version'}
                </p>
              </div>

              <button className="gw-primary"
                disabled={busy || !promptId || !(systemPrompt.trim() || userPrompt.trim())}
                onClick={() => void saveVersion()}>
                <Plus size={14} /> Save new version
              </button>
            </div>

            <label>Load existing version
              <select value={versionId}
                disabled={busy}
                onChange={e =>
                  editVersion(versions.find(v => v.id === e.target.value))
                }>
                <option value="">New template</option>
                {[...versions].reverse().map(v =>
                  <option key={v.id} value={v.id}>
                    v{v.version} - {v.status}
                  </option>
                )}
              </select>
            </label>

            <label>System prompt
              <textarea className="pe-code" rows={8}
                value={systemPrompt}
                placeholder="Define the model's instructions..."
                disabled={!promptId}
                onChange={e => setSystemPrompt(e.target.value)} />
            </label>

            <label>User prompt template
              <textarea className="pe-code" rows={5}
                value={userPrompt}
                placeholder={'Example: Classify this request: {{case}}'}
                disabled={!promptId}
                onChange={e => setUserPrompt(e.target.value)} />
            </label>

            <div className="pe-variables">
              <strong>Variables</strong>

              {variableNames.length
                ? variableNames.map(name =>
                    <code key={name}>{`{{${name}}}`}</code>
                  )
                : <span>None detected</span>}
            </div>

            <div className="gw-form-grid">
              <label>Temperature: {temperature}
                <input type="range"
                  min={0} max={1} step={0.1}
                  value={temperature}
                  onChange={e => setTemperature(Number(e.target.value))} />
              </label>

              <label>Max output tokens
                <input type="number" min={1} max={8192}
                  value={maxTokens}
                  onChange={e => setMaxTokens(Number(e.target.value))} />
              </label>
            </div>
          </section>

          <div className="pe-side">
            <section className="gw-panel">
              <h2><History size={17} /> Version history</h2>

              <div className="pe-history">
                {[...versions].reverse().map(v =>
                  <button key={v.id}
                    className={v.id === versionId
                      ? 'pe-version selected'
                      : 'pe-version'}
                    onClick={() => editVersion(v)}>
                    <strong>v{v.version}</strong>
                    <span className={`gw-status ${v.status === 'production' ? 'active' : ''}`}>
                      {v.status}
                    </span>
                  </button>
                )}
              </div>

              {!versions.length && (
                <p className="gw-empty">Save a version to begin.</p>
              )}
            </section>

            <section className="gw-panel">
              <h2><Rocket size={17} /> Production release</h2>
              <p className="gw-muted">
                Promotion takes effect immediately at the gateway.
                Only saved versions are promoted.
              </p>
              <button className="gw-primary pe-full"
                disabled={busy || !version || version.status === 'production'}
                onClick={() => void promote()}>
                Promote {version ? `v${version.version}` : 'version'}
              </button>
            </section>

            <section className="gw-panel">
              <h2><FlaskConical size={17} /> Compare versions</h2>
              <p className="gw-muted">
                Run the same dataset against Gemini and Groq.
              </p>
              <button className="gw-button pe-full"
                onClick={() => setTab('evaluations')}>
                Configure evaluation
              </button>
            </section>
          </div>
        </div>
      )}

      {tab === 'datasets' && (
        <div className="gw-grid">

          <section className="gw-panel">
            <div className="gw-panel-heading">
              <h2><Database size={18} /> Datasets</h2>
              <button className="gw-primary"
                disabled={busy || !teamId}
                onClick={() => setCreatingDataset(!creatingDataset)}>
                <Plus size={14} /> Add dataset
              </button>
            </div>

            {creatingDataset && (
              <form className="gw-form"
                onSubmit={e => {
                  e.preventDefault()
                  void createDataset()
                }}>
                <label>Dataset name
                  <input required value={datasetName}
                    onChange={e => setDatasetName(e.target.value)} />
                </label>
                <button className="gw-primary" disabled={busy}>
                  Create dataset
                </button>
              </form>
            )}

            {datasets.map(d =>
              <button key={d.id}
                className={d.id === datasetId
                  ? 'pe-prompt selected'
                  : 'pe-prompt'}
                disabled={busy}
                onClick={() => void action(() => loadDataset(d.id))}>
                <div>
                  <strong>{d.name}</strong>
                  <small>
                    {d.id === datasetId
                      ? `${items.length} cases`
                      : d.item_count == null
                        ? 'Dataset'
                        : `${d.item_count} cases`}
                  </small>
                </div>
                <ChevronRight size={14} />
              </button>
            )}

            {!datasets.length && (
              <p className="gw-empty">No datasets yet.</p>
            )}
          </section>

          <section className="gw-panel">
            <h2>Add evaluation case</h2>

            <form onSubmit={e => {
              e.preventDefault()
              void addCase()
            }}>
              <label>Input variables (JSON)
                <textarea rows={6} className="pe-code"
                  value={caseInput}
                  onChange={e => setCaseInput(e.target.value)}
                  placeholder={'{"case": "The order arrived damaged"}'} />
              </label>

              <label>Expected output
                <textarea required rows={3}
                  value={expectedOutput}
                  onChange={e => setExpectedOutput(e.target.value)}
                  placeholder="Enter expected text or valid JSON" />
              </label>

              <button className="gw-primary"
                disabled={busy || !datasetId || !expectedOutput.trim()}>
                <Plus size={14} /> Add case
              </button>
            </form>
          </section>

          <section className="gw-panel pe-wide">
            <h2>Dataset cases ({items.length})</h2>

            <div className="gw-table">
              <table>
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Input variables</th>
                    <th>Expected output</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, index) =>
                    <tr key={item.id}>
                      <td>{index + 1}</td>
                      <td><pre className="pe-output">{display(item.input)}</pre></td>
                      <td><pre className="pe-output">{display(item.expected_output)}</pre></td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {!items.length && (
              <p className="gw-empty">Add cases to evaluate your prompts.</p>
            )}
          </section>
        </div>
      )}

      {tab === 'evaluations' && (
        <>
          <div className="gw-grid">
            <section className="gw-panel">
              <h2><FlaskConical size={18} /> New evaluation</h2>

              <label>Prompt
                <select value={promptId} disabled={busy}
                  onChange={e => {
                    const id = e.target.value
                    void action(() => loadPrompt(id))
                  }}>
                  <option value="">Select prompt</option>
                  {prompts.map(p =>
                    <option key={p.id} value={p.id}>{p.name}</option>
                  )}
                </select>
              </label>

              <div className="gw-form-grid">
                <label>Baseline version
                  <select value={versionA}
                    onChange={e => setVersionA(e.target.value)}>
                    <option value="">Select version</option>
                    {versions.map(v =>
                      <option key={v.id} value={v.id}>
                        v{v.version} - {v.status}
                      </option>
                    )}
                  </select>
                </label>

                <label>Candidate version
                  <select value={versionB}
                    onChange={e => setVersionB(e.target.value)}>
                    <option value="">Select version</option>
                    {versions.map(v =>
                      <option key={v.id} value={v.id}>
                        v{v.version} - {v.status}
                      </option>
                    )}
                  </select>
                </label>
              </div>

              <label>Evaluation dataset
                <select value={datasetId} disabled={busy}
                  onChange={e => {
                    const id = e.target.value
                    void action(() => loadDataset(id))
                  }}>
                  <option value="">Select dataset</option>
                  {datasets.map(d =>
                    <option key={d.id} value={d.id}>{d.name}</option>
                  )}
                </select>
              </label>

              <div className="pe-providers">
                <span>Gemini</span>
                <span>Groq</span>
              </div>

              <p className="gw-muted">
                {items.length} dataset cases x 2 versions x 2 models
              </p>

              <button className="gw-primary pe-full"
                disabled={
                  busy || activeRun(run?.status)
                  || !versionA || !versionB
                  || versionA === versionB
                  || !datasetId || items.length === 0
                }
                onClick={() => void startRun()}>
                <Play size={15} /> Run evaluation
              </button>
            </section>

            <section className="gw-panel">
              <h2><History size={18} /> Evaluation history</h2>

              <div className="pe-history">
                {runs.map(r =>
                  <button className={run?.id === r.id
                    ? 'pe-prompt selected'
                    : 'pe-prompt'}
                    key={r.id}
                    disabled={busy}
                    onClick={() => void action(() => loadRun(r.id))}>
                    <div>
                      <strong>{r.id.slice(0, 8)}</strong>
                      <small>{
                        r.created_at
                          ? new Date(r.created_at).toLocaleString()
                          : 'Evaluation run'
                      }</small>
                    </div>
                    <span className={`gw-status ${r.status === 'completed' ? 'active' : r.status === 'failed' ? 'suspended' : ''}`}>
                      {r.status}
                    </span>
                  </button>
                )}

                {!runs.length && (
                  <p className="gw-empty">No evaluation runs yet.</p>
                )}
              </div>
            </section>
          </div>

          <section className="gw-panel">
            <div className="gw-panel-heading">
              <h2>Evaluation results</h2>

              {run && (
                <span className={`gw-status ${run.status === 'completed' ? 'active' : run.status === 'failed' ? 'suspended' : ''}`}>
                  {run.status}
                </span>
              )}
            </div>

            {run ? (
              <>
                <p className="gw-muted">
                  Run: {run.id}
                </p>

                <p>
                  {completedCases} completed
                  {totalCases ? ` of ${totalCases}` : ''} cases
                </p>

                {progress !== null && (
                  <div className="gw-progress">
                    <div style={{ width: `${progress}%` }} />
                  </div>
                )}

                {activeRun(run.status) && (
                  <p className="gw-muted">
                    Background worker running. Updates every 2 seconds.
                  </p>
                )}

                {run.summary?.error && (
                  <div className="gw-message gw-error" role="alert">
                    {run.summary.error}
                  </div>
                )}

                <div className="pe-comparison-grid">
                  {comparisons.map((c, i) =>
                    <div className="pe-comparison" key={`${c.version}-${c.model}-${i}`}>
                      <small>VERSION {c.version}</small>
                      <h3>{c.model}</h3>
                      <strong className="pe-accuracy">
                        {(Number(c.accuracy) * 100).toFixed(1)}%
                      </strong>
                      <div className="gw-progress">
                        <div style={{
                          width: `${Math.max(0, Math.min(100, Number(c.accuracy) * 100))}%`
                        }} />
                      </div>
                      <dl>
                        <dt>Average latency</dt>
                        <dd>{duration(c.average_latency_ms)}</dd>
                        <dt>Recorded cost</dt>
                        <dd>{money(c.cost_inr)}</dd>
                        <dt>Errors</dt>
                        <dd>{c.errors}</dd>
                        <dt>Unknown cost cases</dt>
                        <dd>{c.unknown_cost_cases ?? 0}</dd>
                      </dl>
                    </div>
                  )}
                </div>

                {!!run.results?.length && (
                  <>
                    <h2 className="pe-result-heading">Individual test results</h2>

                    <div className="gw-table">
                      <table>
                        <thead>
                          <tr>
                            <th>Version / Model</th>
                            <th>Result</th>
                            <th>Output</th>
                            <th>Latency</th>
                            <th>Cost</th>
                            <th>Trace ID</th>
                          </tr>
                        </thead>
                        <tbody>
                          {run.results.map((result, index) =>
                            <tr key={result.id || index}>
                              <td>
                                v{result.version ?? '-'}
                                <small>{result.model || result.requested_model || '-'}</small>
                              </td>
                              <td>
                                <span className={`gw-status ${result.passed ? 'active' : 'suspended'}`}>
                                  {result.error_message
                                    ? 'Error'
                                    : result.passed
                                      ? 'Pass'
                                      : 'Fail'}
                                </span>
                              </td>
                              <td>
                                <pre className="pe-output">
                                  {result.error_message || display(result.actual_output)}
                                </pre>
                              </td>
                              <td>{duration(result.latency_ms)}</td>
                              <td>
                                {result.accounting_known === false
                                  ? 'Unknown'
                                  : money(result.cost_inr)}
                              </td>
                              <td className="pe-trace-id">
                                {result.gateway_request_id || '-'}
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </>
            ) : (
              <p className="gw-empty">
                Run an evaluation to see accuracy, latency and cost.
              </p>
            )}
          </section>
        </>
      )}
    </div>
  )
}
