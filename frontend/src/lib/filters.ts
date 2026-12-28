import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import type { Status } from './api'

export const EFFORTS: { name: string; statuses: Status[]; help: string }[] = [
  { name: 'Quick wins', statuses: ['FIXABLE_UNTAGGED'], help: 'The forced track is already there, just not marked.' },
  { name: 'Needs analysis', statuses: ['DERIVABLE', 'UNKNOWN'], help: 'The audio has to be checked for foreign speech.' },
  { name: 'Needs acquiring', statuses: ['MISSING', 'BITMAP_ONLY'], help: 'A subtitle has to come from somewhere else.' },
]

export const FACETS = ['status', 'kind', 'language', 'root', 'container', 'format', 'has_pgs', 'other_name'] as const
export type Facet = (typeof FACETS)[number]
const FILTER_KEYS = ['q', 'view', ...FACETS]

/** All list state lives in the URL, so any view can be bookmarked. */
export function useFilters() {
  const [params, setParams] = useSearchParams()

  const update = useCallback(
    (change: (p: URLSearchParams) => void, keepPage = false) =>
      setParams((old) => {
        const next = new URLSearchParams(old)
        change(next)
        if (!keepPage) next.delete('page')
        return next
      }, { replace: true }),
    [setParams],
  )

  const toggle = useCallback(
    (facet: Facet, value: string) =>
      update((p) => {
        const values = p.getAll(facet)
        p.delete(facet)
        if (facet === 'has_pgs' || facet === 'other_name') {
          if (!values.includes(value)) p.set(facet, value)
          return
        }
        const next = values.includes(value) ? values.filter((v) => v !== value) : [...values, value]
        next.forEach((v) => p.append(facet, v))
      }),
    [update],
  )

  /** Only the filters, for facets, episodes and the export. */
  const filterQuery = useMemo(() => {
    const next = new URLSearchParams()
    for (const key of FILTER_KEYS) params.getAll(key).forEach((v) => v && next.append(key, v))
    return next.toString()
  }, [params])

  return { params, update, toggle, filterQuery }
}
