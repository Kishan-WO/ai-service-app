import Button from '../ui/Button.jsx'
import { KeyValues } from '../common.jsx'
import { toolLabel } from './tools.js'

// The agent is paused. Everything it would send is shown, because that is what gets approved.
export default function ApprovalCard({ waiting, onDecide }) {
  const minutes = Math.round((waiting.expires_in_seconds ?? 900) / 60)
  return (
    <div className="card approval" role="alertdialog" aria-label="Your approval is needed">
      <h2>Your approval is needed</h2>
      {waiting.pending.map((p) => (
        <div key={p.id}>
          <strong>{toolLabel(p.tool)}</strong>
          <div className="approval-values">
            <KeyValues rows={Object.entries(p.arguments ?? {})} />
          </div>
        </div>
      ))}
      <p className="muted small">
        Nothing has been done yet. This request expires in {minutes} minutes.
      </p>
      <div className="approval-actions">
        <Button variant="primary" icon="check" onClick={() => onDecide(true)}>
          Approve
        </Button>
        <Button icon="close" onClick={() => onDecide(false)}>
          Reject
        </Button>
      </div>
    </div>
  )
}
