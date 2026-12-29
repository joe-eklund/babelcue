import { DOCS } from '@/components/docs-link'
import { GITHUB } from '@/components/github-link'
import { Failure } from '@/components/status'
import { useScan, useSettings, useVersion } from '@/lib/api'
import { dateTime } from '@/lib/format'

/** Only links: Babelcue does not ask GitHub whether there is a newer version. */
function Version() {
  const { data } = useVersion()
  if (!data) return null
  const { version, revision } = data
  const release = /^\d/.test(version)
  return (
    <section className="grid gap-3">
      <h2 className="font-medium">Version</h2>
      <p className="text-sm">
        {release ? version : version ? `Latest development version (${revision.slice(0, 7)})` : 'Built from source'}
        {'. '}
        <a
          href={release ? `${GITHUB}/releases/tag/v${version}` : version ? `${GITHUB}/commits/${revision}` : `${GITHUB}/releases`}
          target="_blank" rel="noreferrer" className="underline"
        >
          {release || !version ? 'Release notes' : 'What changed'}
        </a>
      </p>
    </section>
  )
}

export function SettingsPage() {
  const { data, error } = useSettings()
  const workers = useScan().data?.workers ?? []
  return (
    <div className="grid gap-8">
      <section className="grid gap-3">
        <h1 className="text-xl font-semibold">Settings</h1>
        <p className="max-w-prose text-sm text-muted-foreground">
          These are the values in effect. To change one, edit <code>.env</code> next to the compose
          file and start the stack again.{' '}
          <a href={`${DOCS}settings/`} target="_blank" rel="noreferrer" className="underline">What each setting does</a>
        </p>
        {error && <Failure error={error} />}
        <dl className="divide-y rounded-xl border text-sm">
          {Object.entries(data ?? {}).map(([name, value]) => (
            <div key={name} className="grid gap-1 px-4 py-2.5 sm:grid-cols-[20rem_1fr]">
              <dt className="font-mono text-xs leading-5">{name}</dt>
              <dd className="break-all">
                {Array.isArray(value) ? value.join(', ') : typeof value === 'boolean' ? (value ? 'On' : 'Off') : String(value)}
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="grid gap-3">
        <h2 className="font-medium">Workers</h2>
        {workers.length === 0 && <p className="text-sm text-muted-foreground">No worker is running. <a href={`${DOCS}troubleshooting/#it-says-that-no-worker-is-running`} target="_blank" rel="noreferrer" className="underline">What to do</a></p>}
        <ul className="divide-y rounded-xl border text-sm empty:hidden">
          {workers.map((w) => (
            <li key={w.hostname + w.started_at} className="flex flex-wrap justify-between gap-2 px-4 py-2.5">
              <span>{w.hostname}</span>
              <span className={w.alive ? '' : 'text-muted-foreground'}>
                {w.alive ? `Running since ${dateTime(w.started_at)}` : `Last seen ${dateTime(w.seen_at)}`}
              </span>
            </li>
          ))}
        </ul>
      </section>
      <Version />
    </div>
  )
}
