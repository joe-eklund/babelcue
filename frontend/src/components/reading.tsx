import { Link } from 'react-router'
import { Bar } from '@/components/bar'
import type { QueuedFile } from '@/lib/api'
import { bytes, queuedName } from '@/lib/format'

const percent = (share: number) => `${Math.round(share * 100)}%`

/** The file that is read completely right now: how far and how fast. The long form has a bar,
 *  and says how much of the time it reads. */
export function Reading({ file, short = false }: { file: QueuedFile; short?: boolean }) {
  const progress = file.progress!
  const { done, size, per_second: speed, reading, others } = progress
  return (
    <div className="grid gap-1.5 text-sm">
      <p className="break-words">
        <span className="text-muted-foreground">Now reading </span>
        <Link to={`/files/${file.file_id}`} className="font-medium underline-offset-4 hover:underline">{queuedName(file)}</Link>
      </p>
      {!short && <Bar value={size ? Math.min(100, (done / size) * 100) : 0} label="Read of this file" />}
      <p className="text-muted-foreground tabular-nums">
        {bytes(done)} of {bytes(size)}
        {speed !== null && ` · ${bytes(speed)}/s${short ? '' : ' on average'}`}
        {!short && reading !== null && ` · reading ${percent(reading)} of the time`}
        {!short && others !== null && ` · other programs wait for the disks ${percent(others)} of the time`}
      </p>
    </div>
  )
}
