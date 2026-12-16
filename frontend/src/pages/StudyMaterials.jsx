import { useEffect, useState } from 'react'
import { getIngestionJob, ingestDocument } from '../api/client.js'
import { ErrorBox, PageHeader } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import FileInput from '../components/ui/FileInput.jsx'
import Input from '../components/ui/Input.jsx'

const FINAL_STATES = new Set(['succeeded', 'failed'])

function IngestionStatus({ initial }) {
  const [job, setJob] = useState(initial)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (FINAL_STATES.has(job.status)) return undefined
    let stopped = false
    let timer

    async function refresh() {
      try {
        const updated = await getIngestionJob(job.job_id)
        if (stopped) return
        setJob(updated)
        setError(null)
        if (!FINAL_STATES.has(updated.status)) timer = window.setTimeout(refresh, 1500)
      } catch (err) {
        if (stopped) return
        setError(err)
        timer = window.setTimeout(refresh, 3000)
      }
    }

    timer = window.setTimeout(refresh, 900)
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [job.job_id, job.status])

  const badge = job.status === 'succeeded' ? 'good' : job.status === 'failed' ? 'bad' : 'warn'
  const progress = job.status === 'running' && job.stage ? ` · ${job.stage}` : ''

  return (
    <article className="card ingestion-job" aria-live="polite">
      <div className="row between">
        <strong>{job.source}</strong>
        <span className={`badge ${badge}`}>{job.status}{progress}</span>
      </div>
      {job.status === 'succeeded' && (
        <p className="muted small">
          Ready for Study Assistant search · {job.chunks_written ?? 0} passages indexed.
        </p>
      )}
      {job.status === 'failed' && <p className="error-text">{job.error || 'Indexing failed.'}</p>}
      {error && <ErrorBox error={error} />}
    </article>
  )
}

export default function StudyMaterials() {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [jobs, setJobs] = useState([])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)

  async function upload(event) {
    event.preventDefault()
    if (!file || uploading) return
    setUploading(true)
    setError(null)
    try {
      const accepted = await ingestDocument(file, title.trim())
      setJobs((current) => [accepted, ...current])
      setFile(null)
      setTitle('')
    } catch (err) {
      setError(err)
    } finally {
      setUploading(false)
    }
  }

  return (
    <>
      <PageHeader title="Study materials">
        Upload course files here. The assistant can search them after background indexing succeeds.
        Files are scoped to your signed-in institute.
      </PageHeader>

      <form className="card upload" onSubmit={upload}>
        <FileInput
          key={file?.name || 'empty'}
          file={file}
          onChange={setFile}
          accept=".txt,.md,.pdf"
          hint=".txt, .md or .pdf, up to 20 MB"
        />
        <div className="row">
          <Input
            className="grow"
            aria-label="Material title (optional)"
            placeholder="Course or material title (optional)"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            maxLength={255}
          />
          <Button type="submit" variant="primary" icon="upload" loading={uploading} disabled={!file}>
            Upload and index
          </Button>
        </div>
      </form>

      <ErrorBox error={error} />

      <section aria-label="Recent uploads">
        <h2>Recent uploads</h2>
        {jobs.length === 0 ? (
          <div className="card"><p className="muted">No uploads in this session yet.</p></div>
        ) : jobs.map((job) => <IngestionStatus key={job.job_id} initial={job} />)}
      </section>
    </>
  )
}
