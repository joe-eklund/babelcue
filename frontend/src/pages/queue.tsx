import { Link, useSearchParams } from 'react-router'
import { GivingWay } from '@/components/giving-way'
import { Reading } from '@/components/reading'
import { Failure } from '@/components/status'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { type QueuedFile, type Step, useQueue, useScan } from '@/lib/api'
import { bytes, dateTime, fileName, number, queuedName, timeLeft } from '@/lib/format'

const PAGE_SIZE = 50
const STEPS: Record<Step, { name: string; help: string }> = {
  tracks: {
    name: 'Read the track list',
    help: 'A quick look at which audio and subtitle tracks the file has.',
  },
  index: {
    name: 'Count lines from the index',
    help: 'Usually about a second. Files without a complete index are then read completely.',
  },
  whole: {
    name: 'Read the whole file',
    help: 'The slow part: the subtitle lines can only be counted by reading everything.',
  },
}

function Name({ file }: { file: QueuedFile }) {
  return (
    <>
      <Link to={`/files/${file.file_id}`} className="font-medium underline-offset-4 hover:underline">{queuedName(file)}</Link>
      <span className="block text-xs break-all text-muted-foreground">{fileName(file.path)}</span>
      {file.retry_at && (
        <span className="block text-xs text-muted-foreground">
          Tries again {dateTime(file.retry_at)}{file.error && `: ${file.error}`}
        </span>
      )}
    </>
  )
}

export function QueuePage() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Math.floor(Number(params.get('page'))) || 1)
  const { data, error } = useQueue(page, PAGE_SIZE)
  const scan = useScan().data
  if (error && !data) return <Failure error={error} />
  if (!data || !scan) return <p className="text-muted-foreground">Loading…</p>

  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE))
  const steps = (Object.keys(STEPS) as Step[]).filter((step) => data.steps[step])
  const short = data.running.filter((file) => file.id !== scan.reading?.id)
  return (
    <div className="grid gap-8 *:min-w-0">
      <header>
        <h1 className="text-2xl font-semibold">Queue</h1>
        <p className="mt-1 text-sm text-muted-foreground tabular-nums">
          {data.total ? `${number(data.total)} ${data.total === 1 ? 'file is' : 'files are'} waiting` : 'No files are waiting'}
          {scan.seconds_left !== null && ` · ${timeLeft(scan.seconds_left)} at the current speed`}
        </p>
        {scan.paused && (
          <p className="mt-1 text-sm">
            Scans are paused, so nothing is read. <Link to="/" className="underline">Continue on the overview</Link>
          </p>
        )}
      </header>

      {steps.length > 0 && (
        <section aria-labelledby="left">
          <h2 id="left" className="mb-3 font-medium">What is left to do</h2>
          <ul className="divide-y rounded-xl border">
            {steps.map((step) => (
              <li key={step} className="flex items-baseline justify-between gap-4 p-4 text-sm">
                <span>
                  <span className="font-medium">{STEPS[step].name}</span>
                  <span className="block text-muted-foreground">{STEPS[step].help}</span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  {number(data.steps[step]!.files)} {data.steps[step]!.files === 1 ? 'file' : 'files'}
                  {step === 'whole' && <span className="block text-muted-foreground">{bytes(data.steps[step]!.bytes)} to read</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(scan.reading || scan.giving_way || short.length > 0) && (
        <section aria-labelledby="now">
          <h2 id="now" className="mb-3 font-medium">Now</h2>
          <div className="grid gap-4 rounded-xl border p-4">
            {scan.reading && <Reading file={scan.reading} />}
            {scan.giving_way && <GivingWay />}
            {short.map((file) => (
              <div key={file.id} className="text-sm">
                <Name file={file} />
                <span className="text-muted-foreground">{STEPS[file.step].name}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {data.total > 0 && (
        <section aria-labelledby="waiting">
          <h2 id="waiting" className="mb-3 font-medium">Waiting, next one first</h2>
          <div className="overflow-hidden rounded-xl border">
            <Table>
              <TableHeader>
                <TableRow><TableHead>File</TableHead><TableHead>What is left</TableHead><TableHead className="text-right">Size</TableHead></TableRow>
              </TableHeader>
              <TableBody>
                {data.waiting.map((file) => (
                  <TableRow key={file.id}>
                    <TableCell className="whitespace-normal"><Name file={file} /></TableCell>
                    <TableCell className="whitespace-normal">{STEPS[file.step].name}</TableCell>
                    <TableCell className="text-right tabular-nums">{bytes(file.size)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          {(pages > 1 || page > 1) && (
            <div className="mt-3 flex items-center justify-end gap-3 text-sm tabular-nums">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setParams({ page: String(Math.min(page - 1, pages)) })}>Previous</Button>
              Page {number(page)} of {number(pages)}
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setParams({ page: String(page + 1) })}>Next</Button>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
