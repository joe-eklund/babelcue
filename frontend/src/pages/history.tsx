import { Link, useParams, useSearchParams } from 'react-router'
import { ChangeTable } from '@/components/change-table'
import { Failure } from '@/components/status'
import { Button } from '@/components/ui/button'
import { type ScanChanges, useChanges, useScanChanges } from '@/lib/api'
import { dateTime, number } from '@/lib/format'

const SCANS = 10
const ROWS = 50
const COUNTED = [
  ['new', 'new'], ['changed', 'changed'], ['replaced', 'replaced'], ['returned', 'back again'], ['gone', 'gone'],
] as const

const summary = (counts: ScanChanges['counts']) =>
  COUNTED.filter(([kind]) => counts[kind]).map(([kind, name]) => `${number(counts[kind]!)} ${name}`).join(', ')

/** The page and the filter, kept in the address. */
function useView() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)
  const attention = params.get('view') === 'attention'
  const go = (to: number, only = attention) =>
    setParams({ ...(only && { view: 'attention' }), ...(to > 1 && { page: String(to) }) })
  return { page, attention, go }
}
type View = ReturnType<typeof useView>

function Header({ title, text, view }: { title: string; text: string; view: View }) {
  const { attention, go } = view
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="mt-1 text-sm text-muted-foreground tabular-nums">{text}</p>
      </div>
      <div role="group" aria-label="Show" className="flex gap-2">
        <Button size="sm" variant={attention ? 'outline' : 'default'} aria-pressed={!attention} onClick={() => go(1, false)}>All</Button>
        <Button size="sm" variant={attention ? 'default' : 'outline'} aria-pressed={attention} onClick={() => go(1, true)}>Needs attention</Button>
      </div>
    </header>
  )
}

function Nothing({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border p-4 text-sm text-muted-foreground">{children}</p>
}

function Pager({ total, size, view: { page, go } }: { total: number; size: number; view: View }) {
  const pages = Math.max(1, Math.ceil(total / size))
  if (pages === 1 && page === 1) return null
  return (
    <div className="flex items-center justify-end gap-3 text-sm tabular-nums">
      <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go(Math.min(page - 1, pages))}>Previous</Button>
      Page {number(page)} of {number(pages)}
      <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => go(page + 1)}>Next</Button>
    </div>
  )
}

export function HistoryPage() {
  const view = useView()
  const { attention } = view
  const { data, error } = useChanges(attention, view.page, SCANS)
  if (error && !data) return <Failure error={error} />
  if (!data) return <p className="text-muted-foreground">Loading…</p>
  return (
    <div className="grid gap-8 *:min-w-0">
      <Header title="History" text="What the scans of the last 90 days found." view={view} />
      {data.scans.length === 0 && (
        <Nothing>
          {attention
            ? 'None of the changed files need attention.'
            : 'Nothing yet. Files show up here when a scan finds that they are new, changed or gone.'}
        </Nothing>
      )}
      {data.scans.map((scan) => (
        <section key={scan.run_id} aria-labelledby={`scan-${scan.run_id}`} className="grid gap-3 *:min-w-0">
          <div>
            <h2 id={`scan-${scan.run_id}`} className="font-medium">Scan of {dateTime(scan.found_at)}</h2>
            {!attention && <p className="text-sm text-muted-foreground tabular-nums">{summary(scan.counts)}</p>}
          </div>
          <ChangeTable scan={scan} attention={attention} />
          {scan.total > scan.rows.length && (
            <Link to={`/history/${scan.run_id}${attention ? '?view=attention' : ''}`} className="text-sm underline underline-offset-4">
              Show all {number(scan.files)} files of this scan
            </Link>
          )}
        </section>
      ))}
      <Pager total={data.total} size={SCANS} view={view} />
    </div>
  )
}

export function ScanPage() {
  const { run = '' } = useParams()
  const view = useView()
  const { attention } = view
  const { data, error } = useScanChanges(run, attention, view.page, ROWS)
  if (error && !data) return <Failure error={error} />
  if (!data) return <p className="text-muted-foreground">Loading…</p>
  return (
    <div className="grid gap-6 *:min-w-0">
      <Link to={`/history${attention ? '?view=attention' : ''}`} className="text-sm underline underline-offset-4">All scans</Link>
      <Header
        title={`Scan of ${dateTime(data.found_at)}`} view={view}
        text={attention ? `${number(data.files)} ${data.files === 1 ? 'file needs' : 'files need'} attention` : summary(data.counts)}
      />
      {data.rows.length > 0
        ? <ChangeTable scan={data} attention={attention} />
        : <Nothing>{attention ? 'None of the changed files need attention.' : 'Nothing is known about this scan.'}</Nothing>}
      <Pager total={data.total} size={ROWS} view={view} />
    </div>
  )
}
