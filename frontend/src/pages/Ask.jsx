// Questions answered only from the organisation's documents (POST /ask), with their sources.
import { useEffect, useRef, useState } from 'react'
import { getDocument, streamAsk } from '../api/client.js'
import { BackendSelect, ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Markdown from '../components/Markdown.jsx'
import Button from '../components/ui/Button.jsx'
import NumberInput from '../components/ui/NumberInput.jsx'

export default function Ask() {
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState([])
  const [conversationId, setConversationId] = useState(null)
  const [backend, setBackend] = useState('hosted')
  const [limit, setLimit] = useState(5)
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState(null)
  const [viewing, setViewing] = useState(null) // a cited document with its text
  const abortRef = useRef(null)

  // leaving the page stops a running answer; the API then also stops the model call
  useEffect(() => () => abortRef.current?.abort(), [])

  const patchLast = (fn) =>
    setTurns((all) => [...all.slice(0, -1), fn(all[all.length - 1])])

  async function ask(e) {
    e.preventDefault()
    const text = question.trim()
    if (!text || streaming) return
    setQuestion('')
    setError(null)
    setViewing(null)
    setStreaming(true)
    const controller = new AbortController()
    abortRef.current = controller
    let started = false
    setTurns((all) => [...all, { question: text, answer: '', status: 'streaming' }])
    try {
      await streamAsk({
        question: text,
        conversationId,
        backend,
        limit,
        signal: controller.signal,
        on: {
          start: (d) => {
            started = true
            setConversationId(d.conversation_id)
            patchLast((t) => ({ ...t, searchQuery: d.search_query, model: d.model }))
          },
          token: (d) => patchLast((t) => ({ ...t, answer: t.answer + d.text })),
          done: (d) => patchLast((t) => ({ ...t, status: 'complete', done: d })),
          error: (d) => patchLast((t) => ({ ...t, status: 'error', errorMessage: d.message })),
        },
      })
    } catch (err) {
      if (err.name === 'AbortError') {
        patchLast((t) => ({ ...t, status: 'cancelled' }))
      } else {
        setError(err)
        if (!started) {
          // the server stored nothing: take the empty turn back and keep the question
          setTurns((all) => all.slice(0, -1))
          setQuestion(text)
        } else {
          patchLast((t) => ({ ...t, status: 'error', errorMessage: err.message }))
        }
      }
    } finally {
      // a stream that ends without done or error did not finish
      setTurns((all) =>
        all.map((t) => (t.status === 'streaming' ? { ...t, status: 'error', errorMessage: 'The answer did not finish.' } : t)),
      )
      setStreaming(false)
      abortRef.current = null
    }
  }

  function newConversation() {
    setTurns([])
    setConversationId(null)
    setError(null)
    setViewing(null)
  }

  async function view(documentId) {
    setError(null)
    try {
      setViewing(await getDocument(documentId))
    } catch (err) {
      setError(err)
    }
  }

  return (
    <>
      <PageHeader title="Ask your documents">
        Answers come only from your organisation&apos;s documents, with numbered sources. Follow-up
        questions use the conversation above.
      </PageHeader>

      {turns.map((t, i) => (
        <div className="card" key={i}>
          <h2>{t.question}</h2>
          {t.searchQuery && t.searchQuery !== t.question && (
            <p className="muted small">Searched for: {t.searchQuery}</p>
          )}
          {t.status === 'streaming' && !t.answer ? <Spinner label="Searching and answering…" /> : <Markdown>{t.answer}</Markdown>}
          {t.status === 'cancelled' && <span className="badge warn">stopped</span>}
          {t.status === 'error' && <span className="badge bad">{t.errorMessage}</span>}
          {t.done && <Sources done={t.done} onView={view} />}
          {t.done && (
            <p className="muted small">
              {t.model}
              {t.done.output_tokens != null && ` · ${t.done.input_tokens} in / ${t.done.output_tokens} out tokens`}
            </p>
          )}
        </div>
      ))}

      <ErrorBox error={error} />

      {viewing && (
        <div className="card">
          <div className="row between">
            <h2>{viewing.title}</h2>
            <Button size="sm" onClick={() => setViewing(null)}>Close</Button>
          </div>
          <pre className="doc-text">{viewing.content}</pre>
        </div>
      )}

      <form className="card" onSubmit={ask}>
        <label>
          Question
          <textarea
            rows={3}
            maxLength={1000}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="In CORS, what is an origin?"
          />
        </label>
        <div className="row">
          <BackendSelect value={backend} onChange={setBackend} direction="up" />
          <span className="inline">
            Sources to search <NumberInput value={limit} onChange={setLimit} min={1} max={20} aria-label="Sources to search" />
          </span>
        </div>
        <div className="row end">
          {turns.length > 0 && (
            <Button onClick={newConversation} disabled={streaming}>New conversation</Button>
          )}
          {streaming ? (
            <Button variant="danger" icon="stop" onClick={() => abortRef.current?.abort()}>Stop</Button>
          ) : (
            <Button type="submit" variant="primary" icon="send" disabled={!question.trim()}>Ask</Button>
          )}
        </div>
        <p className="hint">Each question uses tokens of the embedding service and of the model.</p>
      </form>
    </>
  )
}

// What the `done` event says: the sources the answer cites, and any number it made up.
function Sources({ done, onView }) {
  const citations = done.citations ?? []
  const invalid = done.invalid_citations ?? []
  return (
    <>
      {invalid.length > 0 && (
        <div className="warning" role="alert">
          The answer cites {invalid.map((n) => `[${n}]`).join(', ')}, which no source has. Do not trust
          those references.
        </div>
      )}
      {citations.length === 0 ? (
        <p className="muted small">No sources cited.</p>
      ) : (
        <ul className="sources">
          {citations.map((c) => (
            <li key={c.number}>
              <span className="badge">[{c.number}]</span>
              <span className="grow">
                {c.title}
                {c.page_start != null && (
                  <span className="muted">
                    {' '}
                    · {c.page_start === c.page_end ? `page ${c.page_start}` : `pages ${c.page_start}–${c.page_end}`}
                  </span>
                )}
              </span>
              <Button size="sm" onClick={() => onView(c.document_id)}>View document</Button>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
