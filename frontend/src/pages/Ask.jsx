import { useState } from 'react'
import { streamAsk } from '../api/client.js'
import { BackendSelect, ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Markdown from '../components/Markdown.jsx'
import Button from '../components/ui/Button.jsx'
import Select from '../components/ui/Select.jsx'
import TextArea from '../components/ui/TextArea.jsx'

export default function Ask() {
  const [question, setQuestion] = useState('')
  const [backend, setBackend] = useState('hosted')
  const [mode, setMode] = useState('hybrid')
  const [answer, setAnswer] = useState('')
  const [citations, setCitations] = useState([])
  const [invalidCitations, setInvalidCitations] = useState([])
  const [searchQuery, setSearchQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function ask(event) {
    event.preventDefault()
    if (!question.trim() || loading) return
    setLoading(true)
    setError(null)
    setAnswer('')
    setCitations([])
    setInvalidCitations([])
    setSearchQuery('')
    try {
      await streamAsk(question.trim(), {
        backend,
        mode,
        on: {
          start: (data) => setSearchQuery(data.search_query || ''),
          token: (data) => setAnswer((current) => current + (data.text || '')),
          done: (data) => {
            setCitations(data.citations || [])
            setInvalidCitations(data.invalid_citations || [])
          },
          error: (data) => setError({ message: data.message, code: data.code }),
        },
      })
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <PageHeader title="Ask your documents">
        Ask a question grounded in your organisation’s material. Answers include source citations.
      </PageHeader>
      <form className="card" onSubmit={ask}>
        <label>
          Question
          <TextArea
            rows={3}
            maxLength={1000}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Ask a question about your uploaded documents…"
            required
          />
        </label>
        <div className="row ask-options">
          <label>
            Model
            <BackendSelect value={backend} onChange={setBackend} fullWidth />
          </label>
          <label>
            Retrieval
            <Select
              value={mode}
              onChange={setMode}
              aria-label="Retrieval mode"
              fullWidth
              options={[
                { value: 'hybrid', label: 'Hybrid' },
                { value: 'vector', label: 'Meaning only' },
              ]}
            />
          </label>
          <Button type="submit" variant="primary" loading={loading} disabled={!question.trim()}>
            Ask
          </Button>
        </div>
      </form>

      <ErrorBox error={error} />
      {loading && !answer && <div className="card"><Spinner label="Reading your material…" /></div>}
      {(answer || loading) && (
        <article className="card answer-card">
          <h2>Answer</h2>
          {searchQuery && <p className="muted small">Searched for: {searchQuery}</p>}
          <Markdown>{answer || '…'}</Markdown>
          {invalidCitations.length > 0 && (
            <p className="citation-warning" role="alert">
              Some citation numbers could not be matched to a source: {invalidCitations.join(', ')}.
            </p>
          )}
          {citations.length > 0 && (
            <div className="citation-list">
              <h3>Sources</h3>
              {citations.map((citation) => {
                const page = citation.page_start == null
                  ? ''
                  : citation.page_start === citation.page_end || citation.page_end == null
                    ? ` · page ${citation.page_start}`
                    : ` · pages ${citation.page_start}–${citation.page_end}`
                return (
                  <p key={`${citation.number}-${citation.chunk_id}`}>
                    <span className="badge">[{citation.number}]</span> {citation.title}{page}
                  </p>
                )
              })}
            </div>
          )}
        </article>
      )}
    </>
  )
}
