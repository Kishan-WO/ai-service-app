// Ingestion (POST /ingest and GET /ingest/{job_id}): the API queues a job, a worker parses,
// cleans, chunks, embeds and saves it, and this page asks for the job's status until it ends.
import { useEffect, useRef, useState } from 'react'
import { getIngestJob, ingestFile, ingestUrl } from '../api/client.js'
import { ErrorBox, KeyValues, PageHeader, Spinner, formatDate } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import FileInput from '../components/ui/FileInput.jsx'

const POLL_MS = 1500
const FINAL = new Set(['succeeded', 'failed'])
const STATUS_BADGE = { succeeded: 'badge intent-fees', failed: 'badge bad', running: 'badge warn' }

export default function Ingest() {
  const [mode, setMode] = useState('file')
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [source, setSource] = useState('')
  const [url, setUrl] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)
  const [jobs, setJobs] = useState([]) // the jobs sent from this page, newest first

  async function submit(e) {
    e.preventDefault()
    setSending(true)
    setError(null)
    try {
      const accepted =
        mode === 'file'
          ? await ingestFile(file, { title: title.trim(), source: source.trim() })
          : await ingestUrl(url.trim())
      setJobs((all) => [accepted, ...all])
      setFile(null)
      setTitle('')
      setSource('')
      setUrl('')
    } catch (err) {
      setError(err)
    } finally {
      setSending(false)
    }
  }

  const ready = mode === 'file' ? Boolean(file) : Boolean(url.trim())

  return (
    <>
      <PageHeader title="Ingest">
        Send a file or a link. A background worker makes it searchable; follow the job below.
      </PageHeader>

      <form className="card upload" onSubmit={submit}>
        <div className="tabs">
          <button type="button" className={mode === 'file' ? 'active' : ''} onClick={() => setMode('file')}>File</button>
          <button type="button" className={mode === 'url' ? 'active' : ''} onClick={() => setMode('url')}>Link</button>
        </div>
        {mode === 'file' ? (
          <>
            <FileInput file={file} onChange={setFile} accept=".txt,.md,.pdf" hint=".txt, .md or .pdf, up to 20 MB" />
            <label>
              Title (optional)
              <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={255} />
            </label>
            <label>
              Source (optional)
              <input value={source} onChange={(e) => setSource(e.target.value)} maxLength={512} placeholder="docs/guide.md" />
              <span className="hint">Sending a file with the source of an existing document replaces that document.</span>
            </label>
          </>
        ) : (
          <label>
            Link
            <input value={url} onChange={(e) => setUrl(e.target.value)} maxLength={512} placeholder="https://example.com/guide.md" />
            <span className="hint">A public http or https link to a PDF, Markdown or text file. Web pages are not supported.</span>
          </label>
        )}
        <div className="row">
          <span className="grow" />
          <Button type="submit" variant="primary" icon="upload" loading={sending} disabled={!ready}>Send</Button>
        </div>
        <p className="hint">A processed document is sent to the embedding service, which uses tokens.</p>
      </form>

      <ErrorBox error={error} />

      {jobs.map((job) => (
        <Job key={job.job_id} accepted={job} />
      ))}
      {jobs.length === 0 && <p className="muted">Jobs you send from this page appear here.</p>}

      <JobLookup />
    </>
  )
}

// Asks for a job's status until it has succeeded or failed.
function useJob(jobId) {
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)
  const timer = useRef(null)
  useEffect(() => {
    setJob(null)
    setError(null)
    if (!jobId) return undefined
    const controller = new AbortController()
    async function poll() {
      try {
        const found = await getIngestJob(jobId, controller.signal)
        setJob(found)
        if (!FINAL.has(found.status)) timer.current = setTimeout(poll, POLL_MS)
      } catch (err) {
        if (err.name !== 'AbortError') setError(err)
      }
    }
    poll()
    return () => {
      controller.abort()
      clearTimeout(timer.current)
    }
  }, [jobId])
  return { job, error }
}

function Job({ accepted }) {
  const { job, error } = useJob(accepted.job_id)
  return (
    <div className="card">
      <div className="row between">
        <strong className="wrap">{accepted.source}</strong>
        {job && <span className={STATUS_BADGE[job.status] ?? 'badge'}>{job.status}</span>}
      </div>
      <ErrorBox error={error} />
      {!job && !error && <Spinner label="Reading the job…" />}
      {job && <JobDetails job={job} />}
    </div>
  )
}

function JobDetails({ job }) {
  return (
    <>
      {!FINAL.has(job.status) && <Spinner label={job.stage ? `Stage: ${job.stage}` : 'Waiting for the worker…'} />}
      {job.status === 'failed' && <div className="error">{job.error}</div>}
      {job.status === 'succeeded' && job.chunks_written === 0 && (
        <p className="muted">Nothing needed to change: this file was already processed.</p>
      )}
      <KeyValues
        rows={[
          ['job id', job.job_id],
          ['type', job.source_kind],
          ['stage', job.stage],
          ['attempts', job.attempts],
          ['chunks written', job.chunks_written],
          ['document id', job.document_id],
          ['created', formatDate(job.created_at)],
          ['finished', job.finished_at ? formatDate(job.finished_at) : null],
        ]}
      />
    </>
  )
}

// The API has no list of jobs, so an earlier job is found by its id.
function JobLookup() {
  const [text, setText] = useState('')
  const [jobId, setJobId] = useState('')
  const { job, error } = useJob(jobId)
  return (
    <div className="card">
      <h2>Find a job by its id</h2>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault()
          setJobId(text.trim())
        }}
      >
        <input className="grow" value={text} onChange={(e) => setText(e.target.value)} placeholder="job id" />
        <Button type="submit" disabled={!text.trim()}>Show</Button>
      </form>
      <ErrorBox error={error} />
      {job && (
        <>
          <p>
            <span className={STATUS_BADGE[job.status] ?? 'badge'}>{job.status}</span> {job.source}
          </p>
          <JobDetails job={job} />
        </>
      )}
    </div>
  )
}
