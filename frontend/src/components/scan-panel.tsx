import { Gauge, Pause, Play, RefreshCw, TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { isBusy, useOverview, usePauseScans, useScan, useStartScan } from '@/lib/api'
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
  const pause = usePauseScans()
  if (!scan || !overview) return <div className="h-28 rounded-xl border" />

  const { last, open_jobs: jobs, paused } = scan
  const walking = !!jobs.SCAN
  const probing = jobs.PROBE ?? 0
  const counting = jobs.COUNT_PACKETS ?? 0
  const alive = scan.workers.some((w) => w.alive)
  const checking = counting > 0 && !walking && !probing
  const done = overview.files ? ((overview.files - overview.pending) / overview.files) * 100 : 0

  let headline = 'Not scanned yet'
  if (paused) headline = 'Scans are paused'
  else if (walking) headline = last?.state === 'running' ? `Looking for files in ${last.current_root ?? 'the library'}` : 'Scan is queued'
  else if (probing) headline = 'Reading tracks'
  else if (jobs.RECLASSIFY) headline = 'Applying changed classification settings'
  else if (checking) headline = 'Counting subtitle lines'
  else if (last?.state === 'failed') headline = 'The last scan failed. The worker log says why.'
  else if (last) headline = `Last scan finished ${dateTime(last.finished_at ?? last.started_at)}`

  let next = null
  if (!scan.automatic) next = 'Automatic scans are off'
  else if (alive && scan.next_scan_at) next = `Next scan ${dateTime(scan.next_scan_at)}`

  return (
    <section aria-label="Scan" className="grid gap-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div aria-live="polite">
          <h2 className="font-medium">{headline}</h2>
          <p className="text-sm text-muted-foreground tabular-nums">
            {number(overview.files - overview.pending)} of {number(overview.files)} files read
            {last && !walking && !checking && last.finished_at &&
              ` · ${number(last.files_new)} new, ${number(last.files_changed)} changed, ${number(last.files_missing)} gone in the last scan`}
            {walking && last?.state === 'running' && ` · ${number(last.files_seen)} files seen so far`}
            {checking && ` · ${number(scan.counted)} of ${number(scan.counted + counting)} files counted`}
            {scan.seconds_left !== null && ` · ${timeLeft(scan.seconds_left)}`}
            {counting > 0 && !checking && ` · ${number(counting)} waiting for a subtitle count`}
          </p>
          {next && !paused && <p className="text-sm text-muted-foreground tabular-nums">{next}</p>}
          {paused && (
            <p className="mt-1 max-w-prose text-sm text-muted-foreground">
              Nothing more is read from your library until you continue. Automatic rescans wait too, and a
              restart does not end the pause.
            </p>
          )}
          {checking && !paused && (
            <p className="mt-1 max-w-prose text-sm text-muted-foreground">
              The scan is still running. Most files say how many lines each subtitle track has. These have
              several tracks in one language and do not, so Babelcue reads them completely to count. A track
              with far fewer lines than the others is probably the forced one. You can already use the results
              so far.
            </p>
          )}
        </div>
        <div className="flex gap-2">
          <Button
            variant={paused ? 'default' : 'outline'} disabled={pause.isPending}
            onClick={() => pause.mutate(!paused)}
          >
            {paused ? <Play /> : <Pause />}
            {paused ? 'Continue' : 'Pause'}
          </Button>
          <Button
            variant={paused ? 'outline' : 'default'} disabled={paused || walking || start.isPending}
            onClick={() => start.mutate(undefined)}
          >
            <RefreshCw className={isBusy(scan) ? 'animate-spin motion-reduce:animate-none' : ''} />
            {last ? 'Rescan' : 'Scan library'}
          </Button>
        </div>
      </div>
      {walking && !probing && !paused ? <Bar value={null} label="Scan running" /> : probing > 0 && <Bar value={done} label="Files read" />}
      {checking && <Bar value={(scan.counted / (scan.counted + counting)) * 100} label="Files counted" />}
      {scan.giving_way && (
        <p role="status" className="text-sm">
          <Gauge aria-hidden className="mr-1.5 inline size-4 align-text-bottom" />
          <span className="font-medium">Giving way to other programs:</span> the disks are busy, so Babelcue
          reads in short bursts and leaves most of the time to them. It speeds up by itself when the disks are
          quieter.
        </p>
      )}
      {!alive && (
        <p role="alert" className="text-sm text-destructive">
          No worker is running, so scans will wait. Check the worker container.
        </p>
      )}
      {pause.error && (
        <p role="alert" className="text-sm text-destructive">
          Could not {paused ? 'continue' : 'pause'}: {pause.error.message}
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
