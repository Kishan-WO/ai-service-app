import { useEffect, useRef, useState } from 'react'
import { streamAgent, streamDecision } from '../api/client.js'
import AgentSteps from '../components/agent/AgentSteps.jsx'
import ApprovalCard from '../components/agent/ApprovalCard.jsx'
import { ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Markdown from '../components/Markdown.jsx'
import Button from '../components/ui/Button.jsx'
import TextArea from '../components/ui/TextArea.jsx'

const SAMPLES = [
  'What time is it in India right now?',
  'How do I allow another origin to call my API?',
  "Create a support ticket titled 'Login page error' saying that users get a 403 after the update.",
]

const STOPPED_BECAUSE = {
  step_limit: 'step limit reached',
  time_limit: 'time limit reached',
  cost_limit: 'cost limit reached',
  cost_unknown: 'cost unknown',
  repeated_call: 'repeated the same call',
  model_error: 'the model service failed',
}

// phase: idle -> running -> (waiting -> running)* -> done | failed | stopped
export default function Agent() {
  const [question, setQuestion] = useState('')
  const [asked, setAsked] = useState('')
  const [phase, setPhase] = useState('idle')
  const [steps, setSteps] = useState([])
  const [waiting, setWaiting] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const runId = useRef(null)
  const abortRef = useRef(null)

  // Leaving the page stops a running agent: the API then stops calling the model.
  useEffect(() => () => abortRef.current?.abort(), [])

  // Both streams (a new run, and the answer to an approval) send the same events.
  async function watch(open) {
    const controller = new AbortController()
    abortRef.current = controller
    setPhase('running')
    setError(null)
    let ended = false
    const add = (type) => (data) => setSteps((s) => [...s, { type, ...data }])

    try {
      await open({
        signal: controller.signal,
        on: {
          start: (d) => {
            runId.current = d.run_id
          },
          model: add('model'),
          decision: add('decision'),
          tool_result: add('tool_result'),
          waiting_for_approval: (d) => {
            ended = true
            setWaiting(d)
            setPhase('waiting')
          },
          done: (d) => {
            ended = true
            setResult(d)
            setPhase('done')
          },
          error: (d) => {
            ended = true
            setError(d)
            setPhase('failed')
          },
        },
      })
      if (!ended) {
        setError({ message: 'The connection ended before the run did.' })
        setPhase('failed')
      }
    } catch (err) {
      if (err.name === 'AbortError') {
        setPhase('stopped')
      } else {
        setError(err)
        setPhase('failed')
      }
    } finally {
      abortRef.current = null
    }
  }

  function start(e) {
    e?.preventDefault()
    const text = question.trim()
    if (!text || phase === 'running') return
    runId.current = null
    setAsked(text)
    setSteps([])
    setWaiting(null)
    setResult(null)
    watch((options) => streamAgent(text, options))
  }

  function decide(approve) {
    setWaiting(null)
    watch((options) => streamDecision(runId.current, approve, options))
  }

  const busy = phase === 'running'

  return (
    <>
      <PageHeader title="Agent">
        It searches your documents and uses tools, step by step. Before it changes anything, such as
        creating a ticket, it stops and asks you.
      </PageHeader>

      <form className="card" onSubmit={start}>
        <label>
          What should the agent do?
          <TextArea
            rows={3}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) start(e)
            }}
            maxLength={2000}
            placeholder="Ask a question, or ask for a support ticket…"
          />
        </label>
        <div className="row">
          <span className="muted">Samples:</span>
          {SAMPLES.map((s, i) => (
            <button type="button" className="link" key={s} onClick={() => setQuestion(s)} title={s}>
              {i + 1}
            </button>
          ))}
          <span className="grow" />
          {busy ? (
            <Button icon="stop" onClick={() => abortRef.current?.abort()}>
              Stop
            </Button>
          ) : (
            <Button type="submit" variant="primary" icon="send" disabled={!question.trim()}>
              Run
            </Button>
          )}
        </div>
      </form>

      <ErrorBox error={error} />

      {asked && (
        <div className="card">
          <h2>Steps</h2>
          <p className="muted agent-asked">{asked}</p>
          <AgentSteps steps={steps} />
          {busy && (
            <div className="agent-live">
              <Spinner label={steps.length ? 'Working on the next step…' : 'Thinking…'} />
            </div>
          )}
          {!busy && steps.length === 0 && phase === 'done' && (
            <p className="muted">The model answered without using a tool.</p>
          )}
          {phase === 'stopped' && <p className="muted">You stopped this run.</p>}
        </div>
      )}

      {phase === 'waiting' && waiting && <ApprovalCard waiting={waiting} onDecide={decide} />}

      {result && (
        <div className="card">
          <h2>Answer</h2>
          <Markdown>{result.answer}</Markdown>
          <div className="agent-meta muted small">
            {result.stop_reason !== 'answered' && (
              <span className="badge warn">
                {STOPPED_BECAUSE[result.stop_reason] ?? result.stop_reason}
              </span>
            )}
            <span>{result.steps} steps</span>
            <span>{result.model_calls} model calls</span>
            {result.cost_usd && <span>{Number(result.cost_usd).toFixed(5)} USD</span>}
          </div>
        </div>
      )}
    </>
  )
}
