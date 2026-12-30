import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

export const STATUSES = [
  'FIXABLE_UNTAGGED', 'DERIVABLE', 'MISSING', 'BITMAP_ONLY', 'UNKNOWN', 'ERROR',
  'OK_TAGGED', 'NOT_APPLICABLE',
] as const
export type Status = (typeof STATUSES)[number]

export interface Overview {
  statuses: Record<Status, number>
  titles: number
  files: number
  pending: number
  dismissed: number
}

export interface TitleRow {
  id: number
  kind: 'movie' | 'series' | 'unknown'
  name: string
  year: number | null
  file_count: number
  pending_count: number
  dismissed_count: number
  attention_count: number
  worst_status: Status | null
  languages: string[]
  containers: string[]
  formats: string[]
  roots: string[]
  has_pgs: boolean
  added_at: string
  counts: Record<Status, number>
  single_file_id: number | null
}

export interface TitlePage {
  total: number
  page: number
  page_size: number
  items: TitleRow[]
}

export interface Override {
  id: number
  title_id: number | null
  file_id: number | null
  action: 'dismiss' | 'not_applicable' | 'force_status' | 'set_language'
  value: string | null
  reason: string | null
  created_at: string
}

export interface FileRow {
  id: number
  path: string
  season: number | null
  episode: number | null
  status: Status | null
  dismissed: boolean
  main_language: string | null
  sub_formats: string[]
  container: string | null
  scan_state: string
  error: string | null
  reason: string | null
}

export interface TitleFiles {
  title: { id: number; name: string; year: number | null; kind: string }
  overrides: Override[]
  files: FileRow[]
}

export interface FileDetail {
  file: {
    id: number; path: string; size: number; duration: number | null; container: string | null
    season: number | null; episode: number | null; title_id: number; status: Status | null
    dismissed: boolean; scan_state: string; last_probed_at: string | null; error: string | null
    missing_since: string | null; main_language: string | null; unclear_subtitles: string[]
  }
  title: { id: number; name: string; year: number | null; kind: string }
  classification: {
    status: Status; main_audio_language: string | null; main_language_source: string | null
    matched_track_id: number | null; reasons: string[]; computed_at: string
  } | null
  audio: {
    id: number; index: number; codec: string | null; language: string | null
    title: string | null; channels: number | null; is_default: boolean
  }[]
  subtitles: {
    id: number; source: 'embedded' | 'external'; path: string | null; index: number | null
    codec: string | null; format_kind: 'text' | 'bitmap'; language: string | null
    title: string | null; is_default: boolean; is_forced: boolean; frame_count: number | null
    byte_count: number | null; stats_source: string; duration: number | null
    other_name: boolean
  }[]
  overrides: Override[]
  changes: Change[]
  history: {
    id: number; type: string; state: string; queued_reason: string | null; error: string | null
    created_at: string; finished_at: string | null
  }[]
}

/** What a job still has to do with its file. */
export type Step = 'tracks' | 'index' | 'whole'

export interface QueuedFile {
  id: number; file_id: number; step: Step; path: string; size: number
  name: string | null; year: number | null; season: number | null; episode: number | null
  attempts: number; error: string | null; started_at: string | null; retry_at: string | null
  progress: {
    done: number; size: number; per_second: number | null; reading: number | null
    others: number | null
  } | null
}

export interface Queue {
  steps: Partial<Record<Step, { files: number; bytes: number }>>
  running: QueuedFile[]
  waiting: QueuedFile[]
  total: number
}

/** What a scan found out about one file, or about a library that it saw for the first time. */
export interface Change {
  id: number; run_id: number; found_at: string
  kind: 'new' | 'changed' | 'gone' | 'returned' | 'replaced' | 'library'
  file_id: number | null; path: string | null; name: string | null; year: number | null
  season: number | null; episode: number | null
  old_file_id: number | null; old_path: string | null
  old_size: number | null; size: number | null; video_changed: boolean
  subtitles: 'added' | 'removed' | 'changed' | null
  before: Status | null; after: Status | null; checking: boolean
  root: string | null; files: number | null
}

/** Several episodes of one series with the same kind of change. */
export interface ChangedSeries {
  id: number; kind: Change['kind']; title_id: number; name: string; year: number | null
  episodes: number; statuses: Partial<Record<Status, number>>; checking: number
}

export interface ScanChanges {
  run_id: number
  found_at: string
  counts: Partial<Record<Change['kind'], number>>
  rows: (Change | ChangedSeries)[]
  total: number // rows
  files: number
}

export interface ScanStatus {
  last: {
    id: number; state: 'running' | 'done' | 'failed' | 'interrupted'; current_root: string | null
    files_seen: number; files_new: number; files_changed: number; files_missing: number
    files_skipped: number; warnings: string[]; started_at: string; finished_at: string | null
  } | null
  automatic: boolean
  next_scan_at: string | null
  open_jobs: Record<string, number>
  paused: boolean
  giving_way: boolean
  reading: QueuedFile | null
  counted: number
  seconds_left: number | null
  workers: { hostname: string; started_at: string; seen_at: string; alive: boolean }[]
}

export type Facets = Record<string, { value: string; count: number }[]>

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const reply = await fetch(path, init)
  if (!reply.ok) {
    const body = await reply.json().catch(() => null)
    const detail = body?.detail
    throw new Error(
      typeof detail === 'string' ? detail : (detail?.[0]?.msg ?? `The server answered ${reply.status}`),
    )
  }
  return reply.status === 204 ? (undefined as T) : reply.json()
}

/** The scan drives every other refresh: data only changes while jobs are open. */
export function useScan() {
  return useQuery({
    queryKey: ['scan'],
    queryFn: () => request<ScanStatus>('/api/scan'),
    refetchInterval: ({ state }) => (isBusy(state.data) ? 2000 : 10_000),
  })
}

export function isBusy(scan?: ScanStatus): boolean {
  return !!scan && !scan.paused && Object.values(scan.open_jobs).some((n) => n > 0)
}

/** Fetch everything once more when a scan or its jobs start or end. The timed refreshes
 *  stop with the last job, so without this the final results would never be shown. */
export function useRefreshOnScanChange() {
  const client = useQueryClient()
  const scan = useScan().data
  const state = scan && `${isBusy(scan)} ${scan.last?.id} ${scan.last?.state}`
  const seen = useRef(state)
  useEffect(() => {
    if (seen.current && seen.current !== state) client.invalidateQueries({ queryKey: ['data'] })
    seen.current = state
  }, [client, state])
}

function useRefresh(): number | false {
  return isBusy(useScan().data) ? 5000 : false
}

function useGet<T>(path: string) {
  const refetchInterval = useRefresh()
  return useQuery({
    queryKey: ['data', path],
    queryFn: () => request<T>(path),
    placeholderData: keepPreviousData,
    refetchInterval,
  })
}

export const useOverview = () => useGet<Overview>('/api/overview')
export const useTitles = (query: string) => useGet<TitlePage>(`/api/titles?${query}`)
export const useFacets = (query: string) => useGet<Facets>(`/api/facets?${query}`)
export const useQueue = (page: number, size: number) =>
  useGet<Queue>(`/api/queue?page=${page}&page_size=${size}`)
export const useChanges = (attention: boolean, page: number, size: number) =>
  useGet<{ total: number; scans: ScanChanges[] }>(`/api/changes?attention=${attention}&page=${page}&page_size=${size}`)
export const useScanChanges = (run: string, attention: boolean, page: number, size: number) =>
  useGet<ScanChanges>(`/api/changes/${run}?attention=${attention}&page=${page}&page_size=${size}`)
export const useChangedEpisodes = (run: number, series: ChangedSeries, attention: boolean) =>
  useGet<Change[]>(`/api/changes/${run}/episodes?title_id=${series.title_id}&kind=${series.kind}&attention=${attention}`)
export const useVersion = () => useGet<{ version: string; revision: string }>('/api/version')
export const useSettings = () => useGet<Record<string, unknown>>('/api/settings')

export function useTitleFiles(id: number, query: string) {
  const refetchInterval = useRefresh()
  return useQuery({
    queryKey: ['data', 'title', id, query],
    queryFn: () => request<TitleFiles>(`/api/titles/${id}/files?${query}`),
    refetchInterval,
  })
}

export function useFile(id: string) {
  const refetchInterval = useRefresh()
  return useQuery({
    queryKey: ['data', 'file', id],
    queryFn: () => request<FileDetail>(`/api/files/${id}`),
    refetchInterval,
  })
}

function useChange<V>(run: (value: V) => Promise<unknown>) {
  const client = useQueryClient()
  return useMutation({ mutationFn: run, onSuccess: () => client.invalidateQueries() })
}

export interface NewOverride {
  title_id?: number
  file_id?: number
  action: Override['action']
  value?: string
  reason?: string
}

export const useStartScan = () => useChange(() => request('/api/scan', { method: 'POST' }))
export const usePauseScans = () =>
  useChange((paused: boolean) =>
    request('/api/scan/paused', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paused }),
    }),
  )
export const useProbe = () =>
  useChange((id: number) => request(`/api/files/${id}/probe`, { method: 'POST' }))
export const useAddOverride = () =>
  useChange((body: NewOverride) =>
    request('/api/overrides', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  )
export const useRemoveOverride = () =>
  useChange((id: number) => request(`/api/overrides/${id}`, { method: 'DELETE' }))
