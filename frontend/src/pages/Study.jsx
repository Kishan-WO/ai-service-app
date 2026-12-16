import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  decideStudyAgentRun,
  startStudyAgent,
  streamStudyAsk,
} from '../api/client.js'
import { ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Markdown from '../components/Markdown.jsx'
import Button from '../components/ui/Button.jsx'
import Input from '../components/ui/Input.jsx'
import Select from '../components/ui/Select.jsx'
import TextArea from '../components/ui/TextArea.jsx'

export default function Study({ initialView = 'ask' }) {
  const [view, setView] = useState(initialView)
  const [question, setQuestion] = useState('')
  const [course, setCourse] = useState('')
  const [language, setLanguage] = useState('')
  const [answer, setAnswer] = useState('')
  const [citations, setCitations] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [agentRun, setAgentRun] = useState(null)

  useEffect(() => setView(initialView), [initialView])

  async function ask(event) {
    event.preventDefault()
    if (!question.trim() || loading) return
    setLoading(true)
    setError(null)
    setAnswer('')
    setCitations([])
    try {
      await streamStudyAsk(question.trim(), {
        course: course.trim(),
        responseLanguage: language,
        on: {
          token: (data) => setAnswer((current) => current + (data.text || '')),
          done: (data) => setCitations(data.citations || []),
          error: (data) => setError({ message: data.message, code: data.code }),
        },
      })
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  async function startToolRun(event) {
    event.preventDefault()
    if (!question.trim() || loading) return
    setLoading(true)
    setError(null)
    setAgentRun(null)
    try {
      setAgentRun(await startStudyAgent(question.trim()))
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  async function decide(approve) {
    if (!agentRun || loading) return
    setLoading(true)
    setError(null)
    try {
      setAgentRun(await decideStudyAgentRun(agentRun.run_id, approve))
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <PageHeader title={view === 'tools' ? 'Study MCP tools' : 'Study assistant'}>
        Ask from your institute’s study material, or use the MCP tools to search material and propose a doubt ticket.
      </PageHeader>

      <div className="study-material-link">
        <Link className="btn secondary" to="/study/materials">Upload study material</Link>
      </div>

      <div className="tabs" role="tablist" aria-label="Study assistant mode">
        <button type="button" role="tab" aria-selected={view === 'ask'} className={view === 'ask' ? 'active' : ''} onClick={() => setView('ask')}>
          Ask study material
        </button>
        <button type="button" role="tab" aria-selected={view === 'tools'} className={view === 'tools' ? 'active' : ''} onClick={() => setView('tools')}>
          MCP tools
        </button>
      </div>

      {view === 'ask' ? (
        <>
          <form className="card" onSubmit={ask}>
            <label>
              Course (optional)
              <Input value={course} onChange={(event) => setCourse(event.target.value)} maxLength={120} placeholder="For example, Astronomy 101" />
            </label>
            <label>
              Question
              <TextArea rows={3} maxLength={1000} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask about your study material…" required />
            </label>
            <div className="row ask-options">
              <label>
                Answer language
                <Select
                  value={language}
                  onChange={setLanguage}
                  aria-label="Answer language"
                  fullWidth
                  options={[
                    { value: '', label: 'Use my question’s language' },
                    { value: 'english', label: 'English' },
                    { value: 'hindi', label: 'Hindi' },
                    { value: 'hinglish', label: 'Hinglish' },
                  ]}
                />
              </label>
              <Button type="submit" variant="primary" loading={loading} disabled={!question.trim()}>
                Ask study assistant
              </Button>
            </div>
          </form>
          {loading && !answer && <div className="card"><Spinner label="Searching study material…" /></div>}
          {(answer || loading) && (
            <article className="card answer-card">
              <h2>Answer</h2>
              <Markdown>{answer || '…'}</Markdown>
              {citations.length > 0 && (
                <div className="citation-list">
                  <h3>Sources</h3>
                  {citations.map((citation) => {
                    const page = citation.page_start == null
                      ? ''
                      : citation.page_start === citation.page_end || citation.page_end == null
                        ? ` · page ${citation.page_start}`
                        : ` · pages ${citation.page_start}–${citation.page_end}`
                    return <p key={`${citation.number}-${citation.chunk_id}`}><span className="badge">[{citation.number}]</span> {citation.title}{page}</p>
                  })}
                </div>
              )}
            </article>
          )}
        </>
      ) : (
        <>
          <div className="card mcp-info">
            <strong>Study MCP tools</strong>
            <p className="muted">The assistant can call <code>search_material</code> for your tenant’s sources. It can also propose <code>create_doubt_ticket</code>; you’ll see the exact ticket and approve or reject it before it runs. The current demo uses your signed-in account for approval and keeps tickets in temporary storage.</p>
          </div>
          <form className="card" onSubmit={startToolRun}>
            <label>
              Request
              <TextArea rows={3} maxLength={2000} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Search for a concept, or ask to raise a doubt ticket…" required />
            </label>
            <Button type="submit" variant="primary" loading={loading} disabled={!question.trim()}>
              Run study tools
            </Button>
          </form>
          {loading && <div className="card"><Spinner label="Working with study tools…" /></div>}
          {agentRun?.status === 'waiting_for_approval' && (
            <section className="card approval-review" aria-live="polite">
              <h2>Review before submitting</h2>
              <p>The ticket has not been created. Check the exact details below.</p>
              {agentRun.pending.map((call) => (
                <div className="pending-call" key={call.id}>
                  <span className="badge">{call.tool}</span>
                  <h3>{call.arguments?.title || 'Proposed ticket'}</h3>
                  <p>{call.arguments?.description}</p>
                </div>
              ))}
              <div className="row">
                <Button variant="primary" loading={loading} onClick={() => decide(true)}>Approve ticket</Button>
                <Button variant="danger" loading={loading} onClick={() => decide(false)}>Reject</Button>
              </div>
            </section>
          )}
          {agentRun?.status === 'done' && (
            <article className="card answer-card" aria-live="polite">
              <h2>Result</h2>
              {agentRun.answer && <Markdown>{agentRun.answer}</Markdown>}
              {agentRun.actions?.length > 0 && (
                <div className="action-list">
                  <h3>Tool actions</h3>
                  {agentRun.actions.map((action) => (
                    <p key={`${action.step}-${action.tool}`}><span className={`badge ${action.ok ? 'good' : 'warn'}`}>{action.ok ? 'Completed' : 'Not completed'}</span> {action.tool}</p>
                  ))}
                </div>
              )}
            </article>
          )}
        </>
      )}
      <ErrorBox error={error} />
    </>
  )
}
