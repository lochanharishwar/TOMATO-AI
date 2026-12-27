import { useRef, useState } from 'react'
import { Play, Square, Trash2 } from 'lucide-react'

import { Button, ErrorBox, PageHeader, Panel } from '../components/ui'
import { latency, TOKEN_KEY } from '../lib/api'

const initialRequest = JSON.stringify({
  model: 'auto',
  messages: [
    { role: 'user', content: 'Explain the purpose of an AI gateway in two sentences.' },
  ],
  stream: true,
  stream_options: { include_usage: true },
  max_tokens: 1024,
}, null, 2)

export default function Playground() {
  const demo = !sessionStorage.getItem(TOKEN_KEY)
  const [key, setKey] = useState('')
  const [body, setBody] = useState(initialRequest)
  const [chaos, setChaos] = useState('')
  const [bypass, setBypass] = useState(false)

  const [result, setResult] = useState(
    demo
      ? 'Example response: An AI gateway centralizes access, routing, usage and reliability across model providers.'
      : ''
  )
  const [raw, setRaw] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState<number | null>(null)
  const [headers, setHeaders] = useState<Record<string, string>>({})

  const controller = useRef<AbortController | null>(null)

  async function run() {
    if (demo) {
      window.dispatchEvent(new Event('tomato-live-request'))
      return
    }

    setError('')
    setResult('')
    setRaw('')
    setHeaders({})
    setElapsed(null)

    let payload: Record<string, unknown>

    try {
      payload = JSON.parse(body)
    } catch {
      setError('Request body must contain valid JSON.')
      return
    }

    const abort = new AbortController()

    controller.current = abort

    setBusy(true)

    const started = performance.now()

    try {
      const response = await fetch('/v1/chat/completions', {
        method: 'POST',
        signal: abort.signal,
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${key.trim()}`,
          ...(chaos ? { 'X-Tomato-Chaos': `fail-provider=${chaos}` } : {}),
          ...(bypass ? { 'X-Tomato-Cache': 'bypass' } : {}),
        },
        body: JSON.stringify(payload),
      })

      const info: Record<string, string> = {
        status: String(response.status),
      }

      response.headers.forEach((value, name) => {
        if (name.startsWith('x-tomato-') || name === 'x-request-id') {
          info[name] = value
        }
      })

      setHeaders(info)

      if (!response.ok) {
        const text = await response.text()
        setRaw(text)
        throw new Error(`Gateway returned HTTP ${response.status}`)
      }

      if (response.headers.get('content-type')?.includes('text/event-stream')) {
        const reader = response.body?.getReader()

        if (!reader) throw new Error('Streaming response unavailable')

        const decoder = new TextDecoder()
        let buffer = ''

        const processLine = (line: string) => {
          if (!line.startsWith('data: ')) return

          const data = line.slice(6).trim()

          if (data === '[DONE]') return

          try {
            const chunk = JSON.parse(data)

            if (chunk.error) setError(chunk.error.message ?? 'Stream interrupted')

            const choice = chunk.choices?.[0]?.delta

            if (choice?.content) {
              setResult(previous => previous + choice.content)
            }

            if (choice?.tool_calls) {
              setResult(previous => previous + '\n[Tool call] ' + JSON.stringify(choice.tool_calls))
            }

            if (chunk.usage) {
              setHeaders(previous => ({
                ...previous,
                usage: JSON.stringify(chunk.usage),
              }))
            }
          } catch {
            // The complete raw SSE response remains visible.
          }
        }

        while (true) {
          const chunk = await reader.read()
          if (chunk.done) break

          const text = decoder.decode(chunk.value, { stream: true })

          setRaw(previous => previous + text)

          buffer += text

          const lines = buffer.split('\n')
          buffer = lines.pop() ?? ''

          lines.forEach(processLine)
        }

        if (buffer) processLine(buffer)
      } else {
        const data = await response.json()

        setRaw(JSON.stringify(data, null, 2))

        const message = data.choices?.[0]?.message

        setResult(
          message?.content ||
          JSON.stringify(message?.tool_calls ?? data, null, 2),
        )
      }
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setError((err as Error).message)
      }
    } finally {
      setElapsed(performance.now() - started)
      setBusy(false)
      controller.current = null
    }
  }

  return (
    <>
      <PageHeader
        title="API Playground"
        subtitle="Execute real OpenAI-compatible gateway requests and inspect the responses."
      />

      <div className="playground-grid">
        <Panel title="Request">
          <div className="endpoint">
            <BadgeMethod /> <code>/v1/chat/completions</code>
          </div>

          <label className="form-field">
            Team API key
            <input
              type="password"
              placeholder="Enter a team API key"
              value={key}
              onChange={e => setKey(e.target.value)}
              autoComplete="off"
            />
          </label>

          <div className="toolbar">
            <label>Chaos test
              <select value={chaos} onChange={e => setChaos(e.target.value)}>
                <option value="">Disabled</option>
                <option value="gemini">Fail Gemini</option>
                <option value="groq">Fail Groq</option>
              </select>
            </label>

            <label>
              <input type="checkbox" checked={bypass} onChange={e => setBypass(e.target.checked)} />
              Bypass cache
            </label>
          </div>

          <textarea
            className="code-editor mono"
            value={body}
            onChange={e => setBody(e.target.value)}
            spellCheck={false}
            aria-label="Request JSON"
          />

          <div className="button-row">
            <Button disabled={busy || (!demo && !key.trim())} onClick={() => void run()}>
              <Play size={16} /> {demo ? 'Access live playground' : busy ? 'Running...' : 'Run request'}
            </Button>

            {busy && (
              <Button variant="outline" onClick={() => controller.current?.abort()}>
                <Square size={15} /> Stop
              </Button>
            )}

            <Button variant="outline" disabled={busy} onClick={() => setBody(initialRequest)}>
              <Trash2 size={15} /> Reset body
            </Button>
          </div>
        </Panel>

        <div className="stack-panels">
          <Panel title="Generated response" action={<span className="muted">{latency(elapsed)}</span>}>
            {error && <ErrorBox>{error}</ErrorBox>}
            <div className="response-text">
              {result || (busy ? 'Waiting for provider...' : 'Run a request to view the response.')}
            </div>
          </Panel>

          <Panel title="Response metadata">
            <pre className="code-output">{JSON.stringify(headers, null, 2)}</pre>
          </Panel>

          <Panel title="Raw response">
            <pre className="code-output">{raw || 'No response yet.'}</pre>
          </Panel>
        </div>
      </div>
    </>
  )
}

function BadgeMethod() {
  return <span className="badge badge-success">POST</span>
}