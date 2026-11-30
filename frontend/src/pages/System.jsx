// Two checks that need no model: GET /health and the demo stream GET /stream/demo.
import { useCallback, useEffect, useRef, useState } from 'react'
import { getHealth, streamDemo } from '../api/client.js'
import { ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import NumberInput from '../components/ui/NumberInput.jsx'

export default function System() {
  return (
    <>
      <PageHeader title="System">Is the API up, and does streaming reach this browser?</PageHeader>
      <Health />
      <Demo />
    </>
  )
}

function Health() {
  const [state, setState] = useState({ loading: true })
  const check = useCallback(() => {
    setState({ loading: true })
    getHealth()
      .then((data) => setState({ data }))
      .catch((error) => setState({ error }))
  }, [])
  useEffect(check, [check])

  return (
    <div className="card">
      <div className="row between">
        <h2>Health</h2>
        <Button size="sm" onClick={check} disabled={state.loading}>Check again</Button>
      </div>
      {state.loading && <Spinner label="Checking…" />}
      {state.data && (
        <span className={state.data.status === 'ok' ? 'badge intent-fees' : 'badge bad'}>
          API status: {state.data.status}
        </span>
      )}
      <ErrorBox error={state.error} />
    </div>
  )
}

function Demo() {
  const [delayMs, setDelayMs] = useState(50)
  const [text, setText] = useState('')
  const [words, setWords] = useState(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState(null)
  const abortRef = useRef(null)
  useEffect(() => () => abortRef.current?.abort(), [])

  async function start() {
    const controller = new AbortController()
    abortRef.current = controller
    setText('')
    setWords(null)
    setError(null)
    setRunning(true)
    try {
      await streamDemo({
        delayMs,
        signal: controller.signal,
        on: {
          token: (d) => setText((t) => (t ? `${t} ${d.text}` : d.text)),
          done: (d) => setWords(d.words),
        },
      })
    } catch (err) {
      if (err.name !== 'AbortError') setError(err)
    } finally {
      setRunning(false)
      abortRef.current = null
    }
  }

  return (
    <div className="card">
      <h2>Streaming demo</h2>
      <p className="muted">A fixed paragraph sent one word at a time. No model is called.</p>
      <div className="row">
        <span className="inline">
          Pause between words (ms)
          <NumberInput value={delayMs} onChange={setDelayMs} min={0} max={1000} step={50} aria-label="Pause between words in milliseconds" />
        </span>
        {running ? (
          <Button variant="danger" icon="stop" onClick={() => abortRef.current?.abort()}>Stop</Button>
        ) : (
          <Button variant="primary" onClick={start}>Start</Button>
        )}
      </div>
      <ErrorBox error={error} />
      {text && <p className="answer">{text}</p>}
      {words !== null && <p className="muted small">Done: {words} words.</p>}
    </div>
  )
}
