import { Link } from 'react-router'
import { ScanPanel } from '@/components/scan-panel'
import { Failure, StatusDot } from '@/components/status'
import { STATUSES, useOverview } from '@/lib/api'
import { number, STATUS_INFO } from '@/lib/format'
import { EFFORTS } from '@/lib/filters'

export function OverviewPage() {
  const { data, error } = useOverview()
  return (
    <div className="grid gap-8">
      <ScanPanel />
      {error && <Failure error={error} />}
      {data && (
        <>
          <section aria-labelledby="by-status">
            <h2 id="by-status" className="mb-3 font-medium">Files by status</h2>
            <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {STATUSES.map((s) => (
                <li key={s}>
                  <Link
                    to={`/titles?status=${s}`}
                    className="grid h-full content-start gap-1 rounded-xl border p-4 transition-colors hover:bg-muted focus-visible:outline-2"
                  >
                    <span className="flex items-center gap-2 text-sm">
                      <StatusDot status={s} />{STATUS_INFO[s].label}
                    </span>
                    <span className="text-3xl font-semibold tabular-nums">{number(data.statuses[s])}</span>
                    <span className="text-sm text-muted-foreground">{STATUS_INFO[s].help}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="by-effort">
            <h2 id="by-effort" className="mb-3 font-medium">What it takes to fix them</h2>
            <ul className="divide-y rounded-xl border">
              {EFFORTS.map((e) => (
                <li key={e.name}>
                  <Link
                    to={`/titles?${e.statuses.map((s) => `status=${s}`).join('&')}`}
                    className="flex items-baseline justify-between gap-4 p-4 hover:bg-muted"
                  >
                    <span>
                      <span className="font-medium">{e.name}</span>
                      <span className="block text-sm text-muted-foreground">{e.help}</span>
                    </span>
                    <span className="text-lg font-semibold tabular-nums">
                      {number(e.statuses.reduce((sum, s) => sum + data.statuses[s], 0))}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-sm text-muted-foreground">
              {number(data.titles)} titles, {number(data.files)} files.{' '}
              <Link to="/titles?view=dismissed" className="underline underline-offset-4">
                {number(data.dismissed)} dismissed files
              </Link>{' '}
              are not counted above.
            </p>
          </section>
        </>
      )}
    </div>
  )
}
