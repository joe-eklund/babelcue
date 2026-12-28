import type { Change, Override, QueuedFile, Status } from './api'

// No amber or orange here: amber is a brand color, not a signal.
export const STATUS_INFO: Record<Status, { label: string; dot: string; help: string }> = {
  FIXABLE_UNTAGGED: {
    label: 'Fixable', dot: 'bg-sky-500',
    help: 'A track that looks forced exists, but is not marked as forced.',
  },
  DERIVABLE: {
    label: 'Derivable', dot: 'bg-violet-500',
    help: 'A full text track exists that a forced one could be derived from.',
  },
  MISSING: {
    label: 'Missing', dot: 'bg-fuchsia-700',
    help: 'There is no subtitle in your language.',
  },
  BITMAP_ONLY: {
    label: 'Image only', dot: 'bg-pink-400',
    help: 'Only image subtitles (PGS or VobSub), none marked as forced.',
  },
  UNKNOWN: {
    label: 'Unknown', dot: 'bg-slate-400',
    help: 'The audio language is not labeled.',
  },
  ERROR: { label: 'Error', dot: 'bg-red-600', help: 'The file could not be read.' },
  OK_TAGGED: {
    label: 'OK', dot: 'bg-emerald-600',
    help: 'The subtitle you need exists.',
  },
  NOT_APPLICABLE: {
    label: 'Not applicable', dot: 'bg-slate-300 dark:bg-slate-600',
    help: 'There is nothing to translate.',
  },
}

export const FORMAT_NAMES: Record<string, string> = {
  subrip: 'SRT', ass: 'ASS', ssa: 'SSA', mov_text: 'MP4 text', webvtt: 'WebVTT',
  hdmv_pgs_subtitle: 'PGS', dvd_subtitle: 'VobSub', dvb_subtitle: 'DVB',
}
export const formatName = (codec: string) => FORMAT_NAMES[codec] ?? codec

const names = new Intl.DisplayNames(['en'], { type: 'language', fallback: 'code' })
export function languageName(code: string | null): string {
  if (!code) return 'Unlabeled'
  try {
    return names.of(code) ?? code
  } catch {
    return code
  }
}

export const KIND_NAMES: Record<string, string> = {
  movie: 'Movie', series: 'Series', unknown: 'Unsorted',
}

export const number = (n: number) => n.toLocaleString('en')

export function bytes(n: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (n >= 1000 && i < units.length - 1) {
    n /= 1000
    i += 1
  }
  return `${n.toFixed(i && n < 100 ? 1 : 0)} ${units[i]}`
}

export function duration(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  return h ? `${h} h ${m} min` : m ? `${m} min` : `${Math.round(seconds)} s`
}

/** A position in a video: 1:58:32. */
export function clock(seconds: number): string {
  const [h, m, s] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, Math.floor(seconds) % 60]
  return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

/** Rough on purpose: the reading speed varies with file size and storage. */
export function timeLeft(seconds: number): string {
  const minutes = Math.ceil(seconds / 60)
  if (minutes <= 1) return 'about a minute left'
  if (minutes <= 20) return `about ${minutes} minutes left`
  if (minutes <= 90) return `about ${Math.round(minutes / 5) * 5} minutes left`
  return `about ${Math.round(minutes / 60)} hours left`
}

const style = { dateStyle: 'medium', timeStyle: 'short' } as const

/** In the time zone set with TZ, because some browsers report UTC for privacy. */
function dateFormat() {
  const timeZone = document.querySelector<HTMLMetaElement>('meta[name="time-zone"]')?.content || undefined
  try {
    return new Intl.DateTimeFormat(undefined, { ...style, timeZone })
  } catch {
    return new Intl.DateTimeFormat(undefined, style) // a zone this browser does not know
  }
}
const dates = dateFormat()

export const dateTime = (iso: string) => dates.format(new Date(iso))

export const episodeCode = (season: number | null, episode: number | null) =>
  episode === null
    ? null
    : `S${String(season ?? 0).padStart(2, '0')}E${String(episode).padStart(2, '0')}`

export const fileName = (path: string) => path.slice(path.lastIndexOf('/') + 1)

export const queuedName = (f: Pick<QueuedFile, 'name' | 'path' | 'year' | 'season' | 'episode'>) =>
  f.name === null
    ? fileName(f.path)
    : [f.name, f.year && `(${f.year})`, episodeCode(f.season, f.episode)].filter(Boolean).join(' ')

function sizes(c: Change): string {
  if (c.old_size === null || c.size === null) return ''
  const [old, now] = [bytes(c.old_size), bytes(c.size)]
  return old === now ? '' : `, ${old} → ${now}`
}

/** What happened to the file, in a few words. */
export function describeChange(c: Change): string {
  const details = [
    c.video_changed && `video file changed${sizes(c)}`,
    c.subtitles && `subtitle file ${c.subtitles}`,
  ].filter(Boolean).join(', ')
  switch (c.kind) {
    case 'new':
      return 'New'
    case 'gone':
      return 'Gone'
    case 'replaced':
      return c.old_size === c.size ? 'Renamed or moved' : `Replaced${sizes(c)}`
    case 'returned':
      return details ? `Back again, ${details}` : 'Back again'
    case 'library':
      return 'First scan'
    case 'changed':
      return details.charAt(0).toUpperCase() + details.slice(1)
  }
}

export function describeOverride(o: Override): string {
  const scope = o.title_id ? 'Whole title: ' : ''
  switch (o.action) {
    case 'dismiss':
      return `${scope}dismissed`
    case 'not_applicable':
      return `${scope}marked not applicable`
    case 'force_status':
      return `${scope}status set to ${STATUS_INFO[o.value as Status].label}`
    case 'set_language':
      return `${scope}main language set to ${languageName(o.value)}`
  }
}
