import { Pause, Play, RefreshCw, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'
import { Bar } from '@/components/bar'
import { GivingWay } from '@/components/giving-way'
import { Reading } from '@/components/reading'
import { Button } from '@/components/ui/button'
import { isBusy, useOverview, usePauseScans, useScan, useStartScan } from '@/lib/api'
import { dateTime, number, timeLeft } from '@/lib/format'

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
            {checking
              ? `${number(scan.counted)} of ${number(scan.counted + counting)} files counted`
              : `${number(overview.files - overview.pending)} of ${number(overview.files)} files read`}
            {last && !walking && !checking && last.finished_at && (
              <>
                {' · '}
                <Link to="/history" className="underline underline-offset-4">
                  {`${number(last.files_new)} new, ${number(last.files_changed)} changed, ${number(last.files_missing)} gone in the last scan`}
                </Link>
              </>
            )}
            {walking && last?.state === 'running' && ` · ${number(last.files_seen)} files seen so far`}
            {scan.seconds_left !== null && ` · ${timeLeft(scan.seconds_left)}`}
            {counting > 0 && !checking && !walking && ` · ${number(counting)} waiting for a subtitle count`}
          </p>
          {next && !paused && <p className="text-sm text-muted-foreground tabular-nums">{next}</p>}
          {paused && (
            <p className="mt-1 max-w-prose text-sm text-muted-foreground">
              Nothing more is read from your library until you continue. Automatic rescans wait too, and a
              restart does not end the pause.
            </p>
          )}
          {checking && !paused && (
            <details className="mt-1 max-w-prose text-sm text-muted-foreground">
              <summary className="cursor-pointer">You can already use the results. Why is it counting?</summary>
              <p className="mt-1">
                These files have several subtitle tracks in one language and do not say how long each is. One
                with far fewer lines than the others is probably the forced one. Counting is quick if the file
                has a complete index, and slow if all of it must be read.
              </p>
            </details>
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
      {/* While looking for files, the ones it finds are read at once, so the queue is empty every other
          moment. What is shown must not depend on that, or it would come and go. */}
      {walking && !paused ? <Bar value={null} label="Scan running" /> : probing > 0 && <Bar value={done} label="Files read" />}
      {checking && <Bar value={(scan.counted / (scan.counted + counting)) * 100} label="Files counted" />}
      {scan.reading && <Reading file={scan.reading} short />}
      {scan.giving_way && <GivingWay />}
      {(walking || probing + counting > 0) && (
        <p className="flex gap-4 text-sm">
          <Link to="/queue" className="underline underline-offset-4">See the queue</Link>
          <Link to="/history" className="underline underline-offset-4">See the history</Link>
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
