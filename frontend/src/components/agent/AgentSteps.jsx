import Icon from '../Icon.jsx'
import { toolLabel } from './tools.js'

// The path of a run, one line per event: what the model asked for, what you decided, what ran.
export default function AgentSteps({ steps }) {
  return (
    <ol className="steps" aria-live="polite">
      {steps.map((s, i) => (
        <Step key={i} step={s} />
      ))}
    </ol>
  )
}

function Step({ step: s }) {
  if (s.type === 'model') {
    return (
      <li className="step">
        <span className="step-mark">
          <Icon name="sparkle" size={15} />
        </span>
        <div className="step-body">
          <strong>Step {s.step}: the agent wants to</strong>
          {s.thought && <div className="muted small">{s.thought}</div>}
          {s.calls.map((c) => (
            <div className="step-call" key={c.id}>
              {toolLabel(c.tool)}
              {Object.keys(c.arguments ?? {}).length > 0 && (
                <code className="step-args">
                  {Object.entries(c.arguments)
                    .map(([k, v]) => `${k}: ${v}`)
                    .join('\n')}
                </code>
              )}
            </div>
          ))}
        </div>
      </li>
    )
  }
  if (s.type === 'decision') {
    const yes = s.calls.every((c) => c.approved)
    return (
      <li className="step">
        <span className={`step-mark ${yes ? 'good' : 'bad'}`}>
          <Icon name={yes ? 'check' : 'close'} size={15} />
        </span>
        <div className="step-body">{yes ? 'You approved the action' : 'You rejected the action'}</div>
      </li>
    )
  }
  return (
    <li className="step">
      <span className={`step-mark ${s.ok ? 'good' : 'bad'}`}>
        <Icon name={s.ok ? 'check' : 'close'} size={15} />
      </span>
      <div className="step-body">
        {toolLabel(s.tool)}: {s.ok ? 'done' : 'not done'}
        <span className="muted small"> · {s.chars.toLocaleString()} characters returned</span>
      </div>
    </li>
  )
}
