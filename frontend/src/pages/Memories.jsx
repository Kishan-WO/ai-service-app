import { useCallback, useEffect, useState } from 'react'
import { deleteMemory, listMemories } from '../api/client.js'
import { ErrorBox, PageHeader, Spinner, formatDate } from '../components/common.jsx'
import Button from '../components/ui/Button.jsx'
import { useConfirm } from '../components/ui/Confirm.jsx'

export default function Memories() {
  const confirm = useConfirm()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [deleting, setDeleting] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    listMemories()
      .then((data) => setItems(data.items))
      .catch(setError)
      .finally(() => setLoading(false))
  }, [])

  useEffect(load, [load])

  async function forget(memory) {
    const accepted = await confirm({
      title: 'Forget this memory?',
      message: `“${memory.fact}” will be deleted, including older facts it replaced.`,
      confirmLabel: 'Forget',
      danger: true,
    })
    if (!accepted) return
    setDeleting(memory.id)
    setError(null)
    try {
      await deleteMemory(memory.id)
      setItems((current) => current.filter((item) => item.id !== memory.id))
    } catch (err) {
      setError(err)
    } finally {
      setDeleting(null)
    }
  }

  return (
    <>
      <PageHeader title="What the assistant remembers">
        These facts are private to your account. You can remove a memory at any time.
      </PageHeader>
      <ErrorBox error={error} />
      {loading ? (
        <div className="card"><Spinner label="Loading memories…" /></div>
      ) : items.length === 0 ? (
        <div className="card"><p className="muted">No memories saved yet. The assistant may remember useful course details and response preferences from future chats.</p></div>
      ) : (
        <section className="memory-list" aria-label="Saved memories">
          {items.map((memory) => (
            <article className="card memory-item" key={memory.id}>
              <div className="memory-copy">
                <p>{memory.fact}</p>
                <span className="badge">{memory.category}</span>
                <span className="muted small">Saved {formatDate(memory.created_at)}</span>
              </div>
              <Button
                size="sm"
                variant="danger"
                icon="trash"
                loading={deleting === memory.id}
                disabled={deleting !== null}
                onClick={() => forget(memory)}
                aria-label={`Forget memory: ${memory.fact}`}
              >
                Forget
              </Button>
            </article>
          ))}
        </section>
      )}
    </>
  )
}
