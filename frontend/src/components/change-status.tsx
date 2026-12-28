import { StatusLabel } from '@/components/status'
import type { Change } from '@/lib/api'

/** The status before and after the change, or only one if it stayed the same. */
export function ChangeStatus({ change: c }: { change: Change }) {
  if (c.kind === 'library') return null
  if (c.kind === 'gone') {
    return c.before && <span className="inline-flex gap-1.5 text-muted-foreground">Was <StatusLabel status={c.before} /></span>
  }
  const now = c.checking ? <span className="text-muted-foreground">Checking…</span> : <StatusLabel status={c.after} />
  if (!c.before || (!c.checking && c.before === c.after)) return now
  return (
    <span className="inline-flex flex-wrap items-center gap-x-2">
      <span className="text-muted-foreground"><StatusLabel status={c.before} /></span>
      <span><span aria-hidden>→</span><span className="sr-only">is now</span></span>
      {now}
    </span>
  )
}
