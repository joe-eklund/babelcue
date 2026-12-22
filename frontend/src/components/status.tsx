import type { Status } from '@/lib/api'
import { STATUS_INFO } from '@/lib/format'
import { cn } from '@/lib/utils'

export function StatusDot({ status }: { status: Status | null }) {
  return (
    <span
      aria-hidden
      className={cn(
        'inline-block size-2 shrink-0 rounded-full',
        status ? STATUS_INFO[status].dot : 'border border-muted-foreground',
      )}
    />
  )
}

export function StatusLabel({ status, dismissed }: { status: Status | null; dismissed?: boolean }) {
  return (
    <span
      className="inline-flex items-center gap-2 whitespace-nowrap"
      title={status ? STATUS_INFO[status].help : 'Waiting to be probed'}
    >
      <StatusDot status={status} />
      {status ? STATUS_INFO[status].label : 'Not probed yet'}
      {dismissed && <span className="text-muted-foreground">(dismissed)</span>}
    </span>
  )
}

export function Failure({ error }: { error: Error }) {
  return (
    <p role="alert" className="rounded-lg border border-destructive/40 p-4 text-sm text-destructive">
      Could not load this: {error.message}. It will be tried again automatically.
    </p>
  )
}
