// Semantic search over the organisation's chunks (POST /search). No language model.
import { useState } from 'react'
import { search } from '../api/client.js'
import { ErrorBox, PageHeader } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import NumberInput from '../components/ui/NumberInput.jsx'

export default function Search() {
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(5)
  const [threshold, setThreshold] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    if (!query.trim()) return
    setLoading(true)
    setError(null)
    try {
      setResult(await search(query.trim(), limit, threshold === '' ? null : Number(threshold)))
    } catch (err) {
      setResult(null)
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <PageHeader title="Search">
        Finds the chunks closest in meaning to your words. The score is cosine similarity.
      </PageHeader>

      <form className="card" onSubmit={submit}>
        <label>
          Search for
          <input value={query} onChange={(e) => setQuery(e.target.value)} maxLength={1000} placeholder="How do I define a path parameter?" />
        </label>
        <div className="row">
          <span className="inline">
            Results <NumberInput value={limit} onChange={setLimit} min={1} max={50} aria-label="Number of results" />
          </span>
          <span className="inline">
            Minimum score
            <input
              className="short"
              type="number"
              min="0"
              max="1"
              step="0.05"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              placeholder="none"
            />
          </span>
          <span className="grow" />
          <Button type="submit" variant="primary" loading={loading} disabled={!query.trim()}>Search</Button>
        </div>
        <p className="hint">Each search uses tokens of the embedding service.</p>
      </form>

      <ErrorBox error={error} />

      {result && (
        <>
          <p className="muted">
            {result.total} {result.total === 1 ? 'result' : 'results'} for “{result.query}”
          </p>
          {result.results.map((r, i) => (
            <div className="card" key={r.id}>
              <div className="row between">
                <strong>
                  {i + 1}. {r.metadata?.title || r.heading || 'Untitled'}
                </strong>
                <span className="badge">score {r.score.toFixed(4)}</span>
              </div>
              <p className="muted small">
                {r.heading} · chunk {r.chunk_index}
                {r.metadata?.page_start != null && ` · pages ${r.metadata.page_start}–${r.metadata.page_end}`}
              </p>
              <pre className="doc-text">{r.text}</pre>
            </div>
          ))}
        </>
      )}
    </>
  )
}
