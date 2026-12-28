import { ChevronDown, Search, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { StatusDot } from '@/components/status'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { STATUSES, useFacets, type Status } from '@/lib/api'
import { EFFORTS, FACETS, useFilters, type Facet } from '@/lib/filters'
import { formatName, KIND_NAMES, languageName, number, STATUS_INFO } from '@/lib/format'
import { cn } from '@/lib/utils'

const MENUS: { facet: Facet; label: string; name: (v: string) => string }[] = [
  { facet: 'kind', label: 'Kind', name: (v) => KIND_NAMES[v] ?? v },
  { facet: 'language', label: 'Language', name: languageName },
  { facet: 'root', label: 'Library', name: (v) => v },
  { facet: 'container', label: 'Container', name: (v) => v.toUpperCase() },
  { facet: 'format', label: 'Subtitle format', name: formatName },
  { facet: 'has_pgs', label: 'PGS', name: (v) => (v === 'true' ? 'Has PGS' : 'No PGS') },
]
const VIEWS = [
  { value: 'attention', label: 'Needs attention' },
  { value: 'all', label: 'Show all' },
  { value: 'dismissed', label: 'Dismissed' },
]
const chip =
  'inline-flex h-7 items-center gap-1.5 rounded-full border px-3 text-sm whitespace-nowrap hover:bg-muted aria-pressed:border-foreground aria-pressed:bg-muted'

export function FilterBar() {
  const { params, update, toggle, filterQuery } = useFilters()
  const facets = useFacets(filterQuery).data
  const view = params.get('view') ?? 'attention'
  const query = params.get('q') ?? ''
  const [typed, setTyped] = useState(query)
  const [lastQuery, setLastQuery] = useState(query)
  if (query !== lastQuery) {
    // The URL changed from outside, such as by the Back button.
    setLastQuery(query)
    if (query !== typed.trim()) setTyped(query)
  }

  useEffect(() => {
    if (typed.trim() === query) return
    const timer = setTimeout(
      () => update((p) => (typed.trim() ? p.set('q', typed.trim()) : p.delete('q'))), 250,
    )
    return () => clearTimeout(timer)
  }, [typed, query, update])

  const selected = params.getAll('status')
  const count = (facet: Facet, value: string) =>
    facets?.[facet]?.find((f) => f.value === value)?.count ?? 0
  const setStatuses = (statuses: Status[]) =>
    update((p) => {
      p.delete('status')
      statuses.forEach((s) => p.append('status', s))
    })
  const isFiltered = !!query || FACETS.some((f) => params.has(f))

  return (
    <div className="grid gap-3 *:min-w-0">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-56 flex-1">
          <Search aria-hidden className="absolute top-2 left-2.5 size-4 text-muted-foreground" />
          <Input
            type="search" aria-label="Search titles and paths" placeholder="Search titles and paths"
            className="pl-8" value={typed} onChange={(e) => setTyped(e.target.value)}
          />
        </div>
        <div role="group" aria-label="View" className="flex rounded-lg border p-0.5">
          {VIEWS.map((v) => (
            <button
              key={v.value} type="button" aria-pressed={view === v.value}
              onClick={() => update((p) => {
                if (v.value === 'attention') p.delete('view')
                else p.set('view', v.value)
                p.delete('status')
              })}
              className="h-7 rounded-md px-3 text-sm aria-pressed:bg-foreground aria-pressed:text-background"
            >
              {v.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Status">
        {STATUSES.map((s) => (
          <button
            key={s} type="button" className={chip} title={STATUS_INFO[s].help}
            aria-pressed={selected.includes(s)} onClick={() => toggle('status', s)}
          >
            <StatusDot status={s} />
            {STATUS_INFO[s].label}
            <span className="text-muted-foreground tabular-nums">{number(count('status', s))}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {EFFORTS.map((e) => {
          const on = selected.length === e.statuses.length && e.statuses.every((s) => selected.includes(s))
          return (
            <button
              key={e.name} type="button" className={chip} aria-pressed={on} title={e.help}
              onClick={() => setStatuses(on ? [] : e.statuses)}
            >
              {e.name}
            </button>
          )
        })}
        <button
          type="button" className={chip} aria-pressed={params.has('other_name')}
          title="A subtitle file does not have the same name as its video. It may be from an older version."
          onClick={() => update((p) => {
            if (p.has('other_name')) return p.delete('other_name')
            p.set('other_name', 'true')
            p.set('view', 'all') // most of them are OK, which the default view leaves out
            p.delete('status')
          })}
        >
          Subtitle with a different name
        </button>
        <span aria-hidden className="mx-1 h-5 border-l" />
        {MENUS.map(({ facet, label, name }) => {
          const chosen = params.getAll(facet)
          const known = facets?.[facet] ?? []
          // A chosen value with no hits must stay visible, or it could not be removed.
          const options = [
            ...known,
            ...chosen.filter((v) => !known.some((k) => k.value === v)).map((value) => ({ value, count: 0 })),
          ]
          return (
            <DropdownMenu key={facet}>
              <DropdownMenuTrigger
                render={<Button variant="outline" size="sm" className={cn(chosen.length && 'border-foreground')} />}
              >
                {chosen.length === 1 ? name(chosen[0]) : chosen.length ? `${label}: ${chosen.length}` : label}
                <ChevronDown />
              </DropdownMenuTrigger>
              <DropdownMenuContent className="max-h-80 w-auto min-w-48">
                {options.length === 0 && <p className="p-2 text-sm text-muted-foreground">Nothing to choose</p>}
                {options.map((o) => (
                  <DropdownMenuCheckboxItem
                    key={o.value} checked={chosen.includes(o.value)} closeOnClick={false}
                    onCheckedChange={() => toggle(facet, o.value)}
                  >
                    <span className="flex-1">{name(o.value)}</span>
                    <span className="pl-4 text-muted-foreground tabular-nums">{number(o.count)}</span>
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )
        })}
        {isFiltered && (
          <Button
            variant="ghost" size="sm"
            onClick={() => { setTyped(''); update((p) => ['q', ...FACETS].forEach((k) => p.delete(k))) }}
          >
            <X /> Clear filters
          </Button>
        )}
      </div>
    </div>
  )
}
