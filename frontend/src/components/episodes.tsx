import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'
import { Failure, StatusDot, StatusLabel } from '@/components/status'
import { STATUSES, useTitleFiles, type FileRow } from '@/lib/api'
import { episodeCode, fileName, languageName, STATUS_INFO } from '@/lib/format'

function Files({ files }: { files: FileRow[] }) {
  return (
    <ul className="divide-y">
      {files.map((f) => (
        <li key={f.id} className="grid gap-x-4 gap-y-1 px-3 py-2 sm:grid-cols-[1fr_9rem_7rem]">
          <Link to={`/files/${f.id}`} className="min-w-0 hover:underline" title={f.path}>
            {episodeCode(f.season, f.episode) && (
              <span className="mr-2 tabular-nums">{episodeCode(f.season, f.episode)}</span>
            )}
            <span className="break-all text-muted-foreground">{fileName(f.path)}</span>
          </Link>
          <StatusLabel status={f.status} dismissed={f.dismissed} />
          <span className="text-muted-foreground">{f.status && languageName(f.main_language)}</span>
        </li>
      ))}
    </ul>
  )
}

/** The expanded part of a title row: seasons, then episodes. */
export function Episodes({ titleId, query, total }: { titleId: number; query: string; total: number }) {
  const { data, error } = useTitleFiles(titleId, query)
  if (error) return <Failure error={error} />
  if (!data) return <p className="p-3 text-muted-foreground">Loading…</p>

  const seasons = new Map<number | null, FileRow[]>()
  for (const f of data.files) seasons.set(f.season, [...(seasons.get(f.season) ?? []), f])
  const hidden = total - data.files.length

  return (
    <div className="text-sm">
      {data.title.kind !== 'series' ? <Files files={data.files} /> : [...seasons].map(([season, files]) => (
        <details key={season ?? 'none'} open={seasons.size === 1} className="group border-b last:border-0">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 hover:bg-muted">
            <ChevronRight aria-hidden className="size-4 transition-transform group-open:rotate-90" />
            <span className="font-medium">
              {season === null ? 'No season' : season === 0 ? 'Specials' : `Season ${season}`}
            </span>
            <span className="flex flex-wrap gap-x-3 text-muted-foreground">
              {STATUSES.map((s) => [s, files.filter((f) => f.status === s).length] as const)
                .filter(([, n]) => n)
                .map(([s, n]) => (
                  <span key={s} className="inline-flex items-center gap-1.5">
                    <StatusDot status={s} />{n} {STATUS_INFO[s].label.toLowerCase()}
                  </span>
                ))}
            </span>
          </summary>
          <div className="pl-6"><Files files={files} /></div>
        </details>
      ))}
      {hidden > 0 && (
        <p className="px-3 py-2 text-muted-foreground">
          {hidden} more {hidden === 1 ? 'file does' : 'files do'} not match the current filters.
        </p>
      )}
    </div>
  )
}
