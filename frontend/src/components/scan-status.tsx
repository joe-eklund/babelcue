import { RefreshCw } from 'lucide-react'
import { Link, useLocation } from 'react-router'
import { useScan } from '@/lib/api'
import { number, timeLeft } from '@/lib/format'

/** Shows on every page but the overview, which has the full panel, that a scan is running. */
export function ScanStatus() {
  const scan = useScan().data
  const { pathname } = useLocation()
  const probing = scan?.open_jobs.PROBE ?? 0
  const waiting = probing || (scan?.open_jobs.COUNT_PACKETS ?? 0)
  const walking = !!scan?.open_jobs.SCAN
  if (pathname === '/' || !(walking || waiting) || !scan?.workers.some((w) => w.alive)) return null

  const label = walking ? 'Scanning' : `${number(waiting)} left`
  const details = walking
    ? 'Scanning: looking for files'
    : [`Scanning: ${number(waiting)} ${probing ? 'files left to read' : 'files left to count subtitle lines in'}`, scan.seconds_left !== null && timeLeft(scan.seconds_left)]
        .filter(Boolean).join(', ')
  return (
    <Link
      to="/" aria-label={details} title={details}
      className="inline-flex h-8 min-w-8 items-center justify-center gap-1.5 rounded-lg text-sm sm:px-2 text-muted-foreground tabular-nums hover:bg-muted hover:text-foreground"
    >
      <RefreshCw aria-hidden className="size-4 animate-spin motion-reduce:animate-none" />
      <span className="hidden sm:inline">{label}</span>
    </Link>
  )
}
