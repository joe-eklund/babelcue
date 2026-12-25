import { RefreshCw, TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { isBusy, useOverview, useScan, useStartScan } from '@/lib/api'
import { dateTime, number, timeLeft } from '@/lib/format'

function Bar({ value, label }: { value: number | null; label: string }) {
  return (
    <div
      role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={value === null ? undefined : Math.round(value)}
      className="h-1.5 overflow-hidden rounded-full bg-muted"
    >
      <div
        className={value === null ? 'h-full w-1/4 animate-pulse bg-foreground' : 'h-full bg-foreground transition-[width]'}
        style={value === null ? undefined : { width: `${value}%` }}
      />
    </div>
  )
}

export function ScanPanel() {
  const scan = useScan().data
  const overview = useOverview().data
  const start = useStartScan()
  if (!scan || !overview) return <div className="h-28 rounded-xl border" />

  const { last, open_jobs: jobs } = scan
  const walking = !!jobs.SCAN
  const probing = jobs.PROBE ?? 0
  const counting = jobs.COUNT_PACKETS ?? 0
  const alive = scan.workers.some((w) => w.alive)
  const done = overview.files ? ((overview.files - overview.pending) / overview.files) * 100 : 0

  let headline = 'Not scanned yet'
  if (walking) headline = last?.state === 'running' ? `Looking for files in ${last.current_root ?? 'the library'}` : 'Scan is queued'
  else if (probing) headline = 'Reading tracks'
  else if (jobs.RECLASSIFY) headline = 'Applying changed classification settings'
  else if (last?.state === 'failed') headline = 'The last scan failed. The worker log says why.'
  else if (last) headline = `Last scan finished ${dateTime(last.finished_at ?? last.started_at)}`

  return (
    <section aria-label="Scan" className="grid gap-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div aria-live="polite">
          <h2 className="font-medium">{headline}</h2>
          <p className="text-sm text-muted-foreground tabular-nums">
            {number(overview.files - overview.pending)} of {number(overview.files)} files read
            {last && !walking && last.finished_at &&
              ` · ${number(last.files_new)} new, ${number(last.files_changed)} changed, ${number(last.files_missing)} gone in the last scan`}
            {walking && last?.state === 'running' && ` · ${number(last.files_seen)} files seen so far`}
            {scan.seconds_left !== null && ` · ${timeLeft(scan.seconds_left)}`}
            {counting > 0 && ` · ${number(counting)} waiting for a closer look`}
          </p>
        </div>
        <Button onClick={() => start.mutate(undefined)} disabled={walking || start.isPending}>
          <RefreshCw className={isBusy(scan) ? 'animate-spin motion-reduce:animate-none' : ''} />
          {last ? 'Rescan' : 'Scan library'}
        </Button>
      </div>
      {walking && !probing ? <Bar value={null} label="Scan running" /> : probing > 0 && <Bar value={done} label="Files read" />}
      {!alive && (
        <p role="alert" className="text-sm text-destructive">
          No worker is running, so scans will wait. Check the worker container.
        </p>
      )}
      {start.error && <p role="alert" className="text-sm text-destructive">Could not start a scan: {start.error.message}</p>}
      {!!last?.warnings.length && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium">
            <TriangleAlert aria-hidden className="mr-1.5 inline size-4 align-text-bottom" />
            {last.warnings.length} {last.warnings.length === 1 ? 'warning' : 'warnings'} from the last scan
          </summary>
          <ul className="mt-2 grid gap-1 pl-4 break-all text-muted-foreground">
            {last.warnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </details>
      )}
    </section>
  )
}
