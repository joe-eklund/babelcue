import { ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { ChangeStatus } from '@/components/change-status'
import { StatusDot } from '@/components/status'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { type Change, type ChangedSeries, type ScanChanges, STATUSES, useChangedEpisodes } from '@/lib/api'
import { describeChange, fileName, number, queuedName, STATUS_INFO } from '@/lib/format'

const KINDS: Record<Change['kind'], string> = {
  new: 'New', changed: 'Changed', replaced: 'Replaced', returned: 'Back again', gone: 'Gone', library: 'First scan',
}

function FileName({ change: c }: { change: Change }) {
  if (c.kind === 'library') {
    return (
      <>
        <span className="font-medium break-all">{c.root}</span>
        <span className="block text-xs text-muted-foreground">
          {number(c.files!)} {c.files === 1 ? 'file' : 'files'} found. They are not listed one by one.
        </span>
      </>
    )
  }
  return (
    <>
      <Link to={`/files/${c.file_id}`} className="font-medium underline-offset-4 hover:underline">
        {queuedName({ ...c, path: c.path! })}
      </Link>
      <span className="block text-xs break-all text-muted-foreground">{fileName(c.path!)}</span>
      {c.old_path && <span className="block text-xs break-all text-muted-foreground">Before: {fileName(c.old_path)}</span>}
    </>
  )
}

function FileRow({ change, indent }: { change: Change; indent?: boolean }) {
  return (
    <TableRow>
      <TableCell className={indent ? 'pl-8 whitespace-normal' : 'whitespace-normal'}><FileName change={change} /></TableCell>
      <TableCell className="whitespace-normal">{describeChange(change)}</TableCell>
      <TableCell className="whitespace-normal"><ChangeStatus change={change} /></TableCell>
    </TableRow>
  )
}

function Episodes({ run, series, attention }: { run: number; series: ChangedSeries; attention: boolean }) {
  const { data, error } = useChangedEpisodes(run, series, attention)
  if (data) return data.map((c) => <FileRow key={c.id} change={c} indent />)
  return (
    <TableRow>
      <TableCell colSpan={3} className="pl-8 text-muted-foreground">{error ? `Could not load this: ${error.message}` : 'Loading…'}</TableCell>
    </TableRow>
  )
}

function SeriesRow({ run, series, attention }: { run: number; series: ChangedSeries; attention: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <TableRow>
        <TableCell className="whitespace-normal">
          <button
            type="button" aria-expanded={open} onClick={() => setOpen(!open)}
            className="flex items-start gap-2 text-left font-medium hover:underline"
          >
            <ChevronRight aria-hidden className={`mt-0.5 size-4 shrink-0 transition-transform ${open ? 'rotate-90' : ''}`} />
            <span>{series.name}{series.year && ` (${series.year})`}, {number(series.episodes)} episodes</span>
          </button>
        </TableCell>
        <TableCell className="whitespace-normal">{KINDS[series.kind]}</TableCell>
        <TableCell className="whitespace-normal">
          <span className="flex flex-wrap gap-x-3 tabular-nums">
            {series.kind === 'gone' && <span className="text-muted-foreground">Were</span>}
            {STATUSES.filter((s) => series.statuses[s]).map((s) => (
              <span key={s} className="inline-flex items-center gap-1.5 whitespace-nowrap">
                <StatusDot status={s} />{number(series.statuses[s]!)} {STATUS_INFO[s].label}
              </span>
            ))}
            {series.checking > 0 && <span className="text-muted-foreground">Checking {number(series.checking)}…</span>}
          </span>
        </TableCell>
      </TableRow>
      {open && <Episodes run={run} series={series} attention={attention} />}
    </>
  )
}

export function ChangeTable({ scan, attention }: { scan: ScanChanges; attention: boolean }) {
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table className="sm:table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="sm:w-1/2">File</TableHead><TableHead>What happened</TableHead><TableHead>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {scan.rows.map((row) => 'episodes' in row
            ? <SeriesRow key={row.id} run={scan.run_id} series={row} attention={attention} />
            : <FileRow key={row.id} change={row} />)}
        </TableBody>
      </Table>
    </div>
  )
}
