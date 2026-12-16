import { useState } from 'react'
import { search } from '../api/client.js'
import { ErrorBox, PageHeader, Spinner } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import Select from '../components/ui/Select.jsx'
import TextArea from '../components/ui/TextArea.jsx'

export default function Search() {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('hybrid')
  const [limit, setLimit] = useState(5)
  const [results, setResults] = useState([])
  const [searched, setSearched] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function run(event) {
    event.preventDefault()
    if (!query.trim()) return
    setLoading(true)
    setError(null)
    setSearched(true)
    try {
      const response = await search({ query: query.trim(), limit: Number(limit), mode })
      setResults(response.results)
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <PageHeader title="Search">Find passages in your organisation’s uploaded study material.</PageHeader>

      <form className="card" onSubmit={run}>
        <label>
          Search query
          <TextArea
            rows={3}
            maxLength={1000}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="What would you like to find in your documents?"
            required
          />
        </label>
        <div className="row search-options">
          <label>
            Search mode
            <Select
              value={mode}
              onChange={setMode}
              aria-label="Search mode"
              fullWidth
              options={[
                { value: 'hybrid', label: 'Hybrid (meaning + keywords)' },
                { value: 'vector', label: 'Meaning only' },
              ]}
            />
          </label>
          <label>
            Results
            <Select
              value={limit}
              onChange={setLimit}
              aria-label="Number of results"
              fullWidth
              options={[3, 5, 8, 10].map((value) => ({ value, label: String(value) }))}
            />
          </label>
          <Button type="submit" variant="primary" loading={loading} disabled={!query.trim()}>
            Search material
          </Button>
        </div>
      </form>

      <ErrorBox error={error} />
      {loading && <div className="card"><Spinner label="Searching your material…" /></div>}
      {!loading && searched && results.length === 0 && !error && (
        <div className="card"><p className="muted">No matching passages were found.</p></div>
      )}
      {!loading && results.length > 0 && (
        <section className="result-list" aria-label="Search results">
          <p className="muted">{results.length} matching passages</p>
          {results.map((result) => {
            const title = result.metadata?.title || result.heading || 'Study material'
            const start = result.metadata?.page_start
            const end = result.metadata?.page_end
            const page = start == null ? null : start === end || end == null ? `Page ${start}` : `Pages ${start}–${end}`
            return (
              <article className="card search-result" key={result.id}>
                <div className="row between">
                  <h2>{title}</h2>
                  {page && <span className="badge">{page}</span>}
                </div>
                {result.heading && result.heading !== title && <p className="muted small">{result.heading}</p>}
                <p className="search-result-text">{result.text}</p>
                <p className="muted small">Relevance score: {Number(result.score).toFixed(3)}</p>
              </article>
            )
          })}
        </section>
      )}
    </>
  )
}
