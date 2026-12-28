import { Link, useSearchParams } from 'react-router'
import { ChangeStatus } from '@/components/change-status'
import { Failure } from '@/components/status'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { type Change, type Changes, useChanges } from '@/lib/api'
import { dateTime, describeChange, fileName, number, queuedName } from '@/lib/format'

const PAGE_SIZE = 50
const COUNTED = [
  ['new', 'new'], ['changed', 'changed'], ['replaced', 'replaced'], ['returned', 'back again'], ['gone', 'gone'],
] as const

function summary(counts: Changes['runs'][number] = {}) {
  return COUNTED.filter(([kind]) => counts[kind]).map(([kind, name]) => `${number(counts[kind]!)} ${name}`).join(', ')
}

function File({ change: c }: { change: Change }) {
  if (c.kind === 'library') {
    return (
      <>
        <span className="font-medium break-all">{c.root}</span>
        <span className="block text-xs text-muted-foreground">
          {number(c.files!)} {c.files === 1 ? 'file' : 'files'} found. They are not listed one by one.
        </span>
      </>
    )
  }
  return (
    <>
      <Link to={`/files/${c.file_id}`} className="font-medium underline-offset-4 hover:underline">
        {queuedName({ ...c, path: c.path! })}
      </Link>
      <span className="block text-xs break-all text-muted-foreground">{fileName(c.path!)}</span>
      {c.old_path && <span className="block text-xs break-all text-muted-foreground">Before: {fileName(c.old_path)}</span>}
    </>
  )
}

export function HistoryPage() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)
  const attention = params.get('view') === 'attention'
  const { data, error } = useChanges(attention, page, PAGE_SIZE)
  if (error && !data) return <Failure error={error} />
  if (!data) return <p className="text-muted-foreground">Loading…</p>

  const go = (to: number, only = attention) =>
    setParams({ ...(only && { view: 'attention' }), ...(to > 1 && { page: String(to) }) })
  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE))
  const runs = [...new Set(data.items.map((c) => c.run_id))]
  return (
    <div className="grid gap-8 *:min-w-0">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">History</h1>
          <p className="mt-1 text-sm text-muted-foreground">What the scans of the last 90 days found.</p>
        </div>
        <div role="group" aria-label="Show" className="flex gap-2">
          <Button size="sm" variant={attention ? 'outline' : 'default'} aria-pressed={!attention} onClick={() => go(1, false)}>All</Button>
          <Button size="sm" variant={attention ? 'default' : 'outline'} aria-pressed={attention} onClick={() => go(1, true)}>Needs attention</Button>
        </div>
      </header>

      {data.items.length === 0 && (
        <p className="rounded-xl border p-4 text-sm text-muted-foreground">
          {attention
            ? 'None of the changed files need attention.'
            : 'Nothing yet. Files show up here when a scan finds that they are new, changed or gone.'}
        </p>
      )}

      {runs.map((run) => {
        const items = data.items.filter((c) => c.run_id === run)
        return (
          <section key={run} aria-labelledby={`scan-${run}`}>
            <h2 id={`scan-${run}`} className="font-medium">Scan of {dateTime(items[0].found_at)}</h2>
            {!attention && <p className="text-sm text-muted-foreground tabular-nums">{summary(data.runs[run])}</p>}
            <div className="mt-3 overflow-hidden rounded-xl border">
              <Table className="sm:table-fixed">
                <TableHeader>
                  <TableRow>
                    <TableHead className="sm:w-1/2">File</TableHead><TableHead>What happened</TableHead><TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((c) => (
                    <TableRow key={c.id}>
                      <TableCell className="whitespace-normal"><File change={c} /></TableCell>
                      <TableCell className="whitespace-normal">{describeChange(c)}</TableCell>
                      <TableCell className="whitespace-normal"><ChangeStatus change={c} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </section>
        )
      })}

      {(pages > 1 || page > 1) && (
        <div className="flex items-center justify-end gap-3 text-sm tabular-nums">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go(Math.min(page - 1, pages))}>Previous</Button>
          Page {number(page)} of {number(pages)}
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => go(page + 1)}>Next</Button>
        </div>
      )}
    </div>
  )
}
