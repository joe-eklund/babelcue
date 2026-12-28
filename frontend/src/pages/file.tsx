import { Link, useParams } from 'react-router'
import { ChangeStatus } from '@/components/change-status'
import { Decide } from '@/components/decide'
import { Failure, StatusLabel } from '@/components/status'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useFile, useProbe, useRemoveOverride } from '@/lib/api'
import {
  bytes, dateTime, describeChange, describeOverride, duration, episodeCode, fileName, formatName, languageName,
  number, STATUS_INFO,
} from '@/lib/format'

const JOBS: Record<string, string> = { PROBE: 'Read tracks', COUNT_PACKETS: 'Counted subtitle packets' }
const STATES: Record<string, string> = { queued: 'waiting', running: 'running', done: 'done', failed: 'failed' }

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-3 *:min-w-0">
      <h2 className="font-medium">{title}</h2>
      {children}
    </section>
  )
}

function Tracks({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableHeader>
          <TableRow>{head.map((h) => <TableHead key={h}>{h}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>{children}</TableBody>
      </Table>
    </div>
  )
}

export function FilePage() {
  const { id = '' } = useParams()
  const { data, error } = useFile(id)
  const probe = useProbe()
  const remove = useRemoveOverride()
  if (error && !data) return <Failure error={error} />
  if (!data) return <p className="text-muted-foreground">Loading…</p>

  const { file, title, classification: found } = data
  const code = episodeCode(file.season, file.episode)
  const facts = [
    file.container?.toUpperCase(), file.duration && duration(file.duration), bytes(file.size),
    file.last_probed_at && `read ${dateTime(file.last_probed_at)}`,
  ].filter(Boolean)
  const overridden = found && file.status && found.status !== file.status
  const probing = data.history.some((j) => j.type === 'PROBE' && ['queued', 'running'].includes(j.state))

  return (
    <article className="grid gap-8 *:min-w-0">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold text-balance">
            {title.name}{title.year && ` (${title.year})`}{code && ` ${code}`}
          </h1>
          <p className="mt-1 text-sm break-all text-muted-foreground">{file.path}</p>
          <p className="mt-1 text-sm text-muted-foreground">{facts.join(' · ')}</p>
        </div>
        <div className="flex gap-2">
          <Decide target={{ file_id: file.id }} name={fileName(file.path)} />
          <Button variant="outline" disabled={probe.isPending || probing || !!file.missing_since} onClick={() => probe.mutate(file.id)}>
            {probing ? 'Reading…' : 'Read again'}
          </Button>
        </div>
      </header>
      {probe.error && <p role="alert" className="text-sm text-destructive">Could not queue it: {probe.error.message}</p>}
      {file.missing_since && (
        <p role="alert" className="rounded-lg border p-4 text-sm">
          This file has been gone since {dateTime(file.missing_since)}. Decisions are kept in case it comes back.
        </p>
      )}

      <Section title="Result">
        <div className="grid gap-3 rounded-xl border p-4">
          <p className="text-lg font-medium"><StatusLabel status={file.status} dismissed={file.dismissed} /></p>
          {file.status && <p className="text-sm text-muted-foreground">{STATUS_INFO[file.status].help}</p>}
          {file.error && <p className="text-sm break-words text-destructive">{file.error}</p>}
          {found && (
            <div className="text-sm">
              <p className="font-medium">{overridden ? `Detected as ${STATUS_INFO[found.status].label}, because:` : 'Why:'}</p>
              <ul className="mt-1 list-disc pl-5 break-words">{found.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </div>
          )}
        </div>
      </Section>

      {data.overrides.length > 0 && (
        <Section title="Your decisions">
          <ul className="divide-y rounded-xl border">
            {data.overrides.map((o) => (
              <li key={o.id} className="flex items-center justify-between gap-4 p-4 text-sm">
                <span>
                  <span className="first-letter:uppercase inline-block">{describeOverride(o)}</span>
                  <span className="block text-muted-foreground">{[o.reason, dateTime(o.created_at)].filter(Boolean).join(' · ')}</span>
                </span>
                <Button variant="outline" size="sm" disabled={remove.isPending} onClick={() => remove.mutate(o.id)}>Undo</Button>
              </li>
            ))}
          </ul>
          {remove.error && <p role="alert" className="text-sm text-destructive">Not undone: {remove.error.message}</p>}
        </Section>
      )}

      <Section title="Subtitles">
        {data.subtitles.length === 0 ? <p className="text-sm text-muted-foreground">No subtitle tracks or sidecar files.</p> : (
          <Tracks head={['Track', 'Language', 'Format', 'Title', 'Size', 'Flags']}>
            {data.subtitles.map((t) => (
              <TableRow key={t.id} className={t.id === found?.matched_track_id ? 'bg-muted' : ''}>
                <TableCell className="whitespace-normal break-all">
                  {t.source === 'external' ? fileName(t.path!) : `#${t.index}`}
                </TableCell>
                <TableCell>{languageName(t.language)}</TableCell>
                <TableCell>{t.codec ? formatName(t.codec) : 'Unknown'}</TableCell>
                <TableCell className="whitespace-normal">{t.title}</TableCell>
                <TableCell className="tabular-nums">
                  {t.frame_count !== null ? `${number(t.frame_count)} ${t.source === 'external' ? 'lines' : 'packets'}`
                    : t.byte_count !== null ? bytes(t.byte_count) : <span className="text-muted-foreground">Not known</span>}
                </TableCell>
                <TableCell className="space-x-1">
                  {t.is_forced && <Badge>Forced</Badge>}
                  {t.is_default && <Badge variant="secondary">Default</Badge>}
                  {t.source === 'external' && <Badge variant="outline">Sidecar</Badge>}
                  {t.id === found?.matched_track_id && <Badge variant="outline">Decisive</Badge>}
                </TableCell>
              </TableRow>
            ))}
          </Tracks>
        )}
      </Section>

      <Section title="Audio">
        {data.audio.length === 0 ? <p className="text-sm text-muted-foreground">No audio tracks.</p> : (
          <Tracks head={['Track', 'Language', 'Format', 'Title', 'Channels', 'Flags']}>
            {data.audio.map((t) => (
              <TableRow key={t.id}>
                <TableCell>#{t.index}</TableCell>
                <TableCell>{languageName(t.language)}</TableCell>
                <TableCell>{t.codec?.toUpperCase()}</TableCell>
                <TableCell className="whitespace-normal">{t.title}</TableCell>
                <TableCell>{t.channels}</TableCell>
                <TableCell>{t.is_default && <Badge variant="secondary">Default</Badge>}</TableCell>
              </TableRow>
            ))}
          </Tracks>
        )}
      </Section>

      {data.changes.length > 0 && (
        <Section title="Changes found by scans">
          <ul className="divide-y rounded-xl border">
            {data.changes.map((c) => {
              const wasReplaced = c.old_file_id === file.id
              const other = wasReplaced ? { id: c.file_id, path: c.path } : { id: c.old_file_id, path: c.old_path }
              return (
                <li key={c.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 p-4 text-sm">
                  <span className="min-w-0">
                    {describeChange(c)}
                    {other.path && (
                      <span className="block break-all text-muted-foreground">
                        {wasReplaced ? 'Now: ' : 'Before: '}
                        <Link to={`/files/${other.id}`} className="underline underline-offset-4">{fileName(other.path)}</Link>
                      </span>
                    )}
                    <span className="block text-muted-foreground">{dateTime(c.found_at)}</span>
                  </span>
                  <ChangeStatus change={c} />
                </li>
              )
            })}
          </ul>
        </Section>
      )}

      <Section title="History">
        <ul className="grid gap-1 text-sm">
          {data.history.map((j) => (
            <li key={j.id} className="break-words">
              <span className="text-muted-foreground">{dateTime(j.finished_at ?? j.created_at)}</span>{' '}
              {JOBS[j.type] ?? j.type}: {STATES[j.state] ?? j.state}
              {j.queued_reason && <span className="text-muted-foreground"> ({j.queued_reason})</span>}
              {j.error && <span className="text-destructive"> {j.error}</span>}
            </li>
          ))}
        </ul>
      </Section>

      {title.kind === 'series' && (
        <Link to={`/titles?view=all&q=${encodeURIComponent(title.name)}`} className="text-sm underline underline-offset-4">
          All episodes of {title.name}
        </Link>
      )}
    </article>
  )
}
