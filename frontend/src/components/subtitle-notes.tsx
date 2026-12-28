import type { FileDetail } from '@/lib/api'
import { clock, fileName } from '@/lib/format'

type Subtitle = FileDetail['subtitles'][number]
const LATE = 10 // seconds after the end of the video

/** The name that a subtitle file needs to belong to the video for certain. */
function properName(sub: Subtitle, video: string): string {
  const name = fileName(sub.path!)
  const stem = fileName(video).replace(/\.[^.]*$/, '')
  const tags = [sub.language, sub.is_forced && 'forced', ...(sub.title?.split(' ') ?? [])].filter(Boolean)
  return [stem, ...tags].join('.') + name.slice(name.lastIndexOf('.')).toLowerCase()
}

/** What to check about subtitle files that may not be for this version of the video. */
export function SubtitleNotes({ file, subtitles }: { file: FileDetail['file']; subtitles: Subtitle[] }) {
  const files = subtitles.filter((t) => t.source === 'external')
  const isLate = (t: Subtitle) => t.duration !== null && file.duration !== null && t.duration > file.duration + LATE
  const check = files.filter((t) => t.other_name || isLate(t))
  const names = files.map((t) => (t.other_name ? properName(t, file.path) : fileName(t.path!)))
  if (!check.length && !file.unclear_subtitles.length) return null
  return (
    <div className="grid gap-3 rounded-xl border p-4 text-sm">
      {check.map((t) => {
        const name = properName(t, file.path)
        // Two files must not end up with the same name.
        const free = names.filter((n) => n.toLowerCase() === name.toLowerCase()).length === 1
        return (
          <div key={t.id}>
            <p className="font-medium break-words">Check that {fileName(t.path!)} fits</p>
            <p className="break-words text-muted-foreground">
              {t.other_name && 'Its name does not match the video, so it may be from an older version or belong to something else. '}
              {isLate(t) && `It has lines at ${clock(t.duration!)}, but the video ends at ${clock(file.duration!)}, so it is probably for another version. Look for one that fits this video.`}
              {t.other_name && !isLate(t) && (free
                ? <>If the timing is right, rename it to <span className="break-all text-foreground">{name}</span> and this note goes away.</>
                : 'If the timing is right, give it the same name as the video and this note goes away.')}
            </p>
          </div>
        )
      })}
      {file.unclear_subtitles.map((name) => (
        <div key={name}>
          <p className="font-medium break-words">{name} is not counted</p>
          <p className="text-muted-foreground">
            Several videos in the folder could be the one it belongs to. Give it the same name as its video.
          </p>
        </div>
      ))}
    </div>
  )
}
