import {
  columnVisibilityFeature, createColumnHelper, functionalUpdate, rowExpandingFeature,
  rowPaginationFeature, rowSortingFeature, tableFeatures, useTable,
  type ColumnVisibilityState, type ExpandedState,
} from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ChevronRight, Columns3, Download } from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link } from 'react-router'
import { Decide } from '@/components/decide'
import { Episodes } from '@/components/episodes'
import { FilterBar } from '@/components/filter-bar'
import { Failure, StatusLabel } from '@/components/status'
import { Button, buttonVariants } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useTitles, type TitleRow } from '@/lib/api'
import { useFilters } from '@/lib/filters'
import { dateTime, formatName, KIND_NAMES, languageName, number, STATUS_INFO } from '@/lib/format'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 50
const COLUMNS_KEY = 'babelcue.columns'
const EMPTY: TitleRow[] = []

const features = tableFeatures({
  columnVisibilityFeature, rowExpandingFeature, rowPaginationFeature, rowSortingFeature,
})
const helper = createColumnHelper<typeof features, TitleRow>()

function summary(row: TitleRow): string {
  if (row.file_count === 1) return ''
  const parts = []
  if (row.worst_status) {
    const label = STATUS_INFO[row.worst_status].label.toLowerCase()
    const noun = row.kind === 'series' ? 'episodes' : 'files'
    parts.push(`${row.counts[row.worst_status]} of ${row.file_count} ${noun} ${label}`)
  }
  if (row.pending_count) parts.push(`${row.pending_count} not probed yet`)
  return parts.join(', ')
}

// Column ids double as the API's sort keys.
const columns = helper.columns([
  helper.accessor('name', {
    id: 'name', header: 'Title', enableHiding: false,
    cell: ({ row }) => {
      const t = row.original
      const label = <>{t.name}{t.year && <span className="text-muted-foreground"> ({t.year})</span>}</>
      return t.single_file_id ? (
        <Link to={`/files/${t.single_file_id}`} className="block pl-6 font-medium hover:underline">{label}</Link>
      ) : (
        <button
          type="button" aria-expanded={row.getIsExpanded()} onClick={() => row.toggleExpanded()}
          className="flex items-start gap-2 text-left font-medium hover:underline"
        >
          <ChevronRight
            aria-hidden
            className={`mt-0.5 size-4 shrink-0 transition-transform ${row.getIsExpanded() ? 'rotate-90' : ''}`}
          />
          <span>{label}</span>
        </button>
      )
    },
  }),
  helper.accessor('worst_status', {
    id: 'worst', header: 'Status',
    cell: ({ row }) => {
      const t = row.original
      const allDismissed = t.dismissed_count === t.file_count
      return (
        <div>
          {allDismissed ? <span className="text-muted-foreground">Dismissed</span> : <StatusLabel status={t.worst_status} />}
          {summary(t) && <div className="text-xs text-muted-foreground">{summary(t)}</div>}
        </div>
      )
    },
  }),
  helper.accessor('attention_count', {
    id: 'attention', header: 'Need attention',
    cell: ({ row }) => number(row.original.attention_count),
  }),
  helper.accessor('file_count', { id: 'files', header: 'Files', cell: ({ row }) => number(row.original.file_count) }),
  helper.accessor('kind', { id: 'kind', header: 'Kind', enableSorting: false, cell: ({ row }) => KIND_NAMES[row.original.kind] }),
  helper.accessor('languages', {
    id: 'languages', header: 'Language', enableSorting: false,
    cell: ({ row }) => row.original.languages.map(languageName).join(', '),
  }),
  helper.accessor('formats', {
    id: 'formats', header: 'Subtitles', enableSorting: false,
    cell: ({ row }) => row.original.formats.map(formatName).join(', '),
  }),
  helper.accessor('containers', {
    id: 'containers', header: 'Container', enableSorting: false,
    cell: ({ row }) => row.original.containers.join(', ').toUpperCase(),
  }),
  helper.accessor('roots', { id: 'roots', header: 'Library', enableSorting: false, cell: ({ row }) => row.original.roots.join(', ') }),
  helper.accessor('year', { id: 'year', header: 'Year', cell: ({ row }) => row.original.year }),
  helper.accessor('added_at', { id: 'added', header: 'Added', cell: ({ row }) => dateTime(row.original.added_at) }),
  helper.display({
    id: 'decide', header: () => <span className="sr-only">Decide</span>, enableHiding: false, enableSorting: false,
    cell: ({ row }) => <Decide size="sm" target={{ title_id: row.original.id }} name={row.original.name} />,
  }),
])
const HIDDEN: ColumnVisibilityState = { kind: false, containers: false, roots: false, year: false, added: false, files: false }

function storedColumns(): ColumnVisibilityState {
  try {
    return { ...HIDDEN, ...JSON.parse(localStorage.getItem(COLUMNS_KEY) ?? '{}') }
  } catch {
    return HIDDEN
  }
}

export function TitlesPage() {
  const { params, update, filterQuery } = useFilters()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const sort = params.get('sort') ?? 'name'
  const desc = params.get('desc') === '1'
  const [visibility, setVisibility] = useState(storedColumns)
  const [expanded, setExpanded] = useState<ExpandedState>({})

  const { data, error, isPlaceholderData } = useTitles(
    `${filterQuery}&sort=${sort}&desc=${desc}&page=${page}&page_size=${PAGE_SIZE}`,
  )
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const goTo = (n: number) => update((p) => p.set('page', String(n)), true)

  const table = useTable({
    features, columns, data: data?.items ?? EMPTY,
    getRowId: (row) => String(row.id),
    getRowCanExpand: (row) => row.original.single_file_id === null,
    manualSorting: true, manualPagination: true, manualExpanding: true, rowCount: total,
    enableMultiSort: false, enableSortingRemoval: false, sortDescFirst: false,
    state: {
      sorting: [{ id: sort, desc }],
      pagination: { pageIndex: page - 1, pageSize: PAGE_SIZE },
      columnVisibility: visibility,
      expanded,
    },
    onSortingChange: (change) => {
      const [next] = functionalUpdate(change, [{ id: sort, desc }])
      if (!next) return
      update((p) => {
        p.set('sort', next.id)
        if (next.desc) p.set('desc', '1')
        else p.delete('desc')
      })
    },
    onColumnVisibilityChange: (change) => {
      const next = functionalUpdate(change, visibility)
      setVisibility(next)
      localStorage.setItem(COLUMNS_KEY, JSON.stringify(next))
    },
    onExpandedChange: (change) => setExpanded((old) => functionalUpdate(change, old)),
  })

  const isDefaultView = !filterQuery
  return (
    <div className="grid gap-4 *:min-w-0">
      <h1 className="sr-only">Titles</h1>
      <FilterBar />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p aria-live="polite" className="text-sm text-muted-foreground tabular-nums">
          {data && `${number(total)} ${total === 1 ? 'title' : 'titles'}`}
        </p>
        <div className="flex gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="outline" size="sm" />}><Columns3 /> Columns</DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-44">
              {table.getAllLeafColumns().filter((c) => c.getCanHide()).map((c) => (
                <DropdownMenuCheckboxItem
                  key={c.id} checked={c.getIsVisible()} closeOnClick={false}
                  onCheckedChange={(on) => c.toggleVisibility(on)}
                >
                  {c.columnDef.header as string}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <a
            href={`/api/export.csv?${filterQuery}`} download
            className={cn(buttonVariants({ variant: 'outline', size: 'sm' }))}
          >
            <Download /> Export CSV
          </a>
        </div>
      </div>
      {error && <Failure error={error} />}
      <div className={`overflow-hidden rounded-xl border ${isPlaceholderData ? 'opacity-60' : ''}`}>
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id}>
                {group.headers.map((header) => {
                  const sorted = header.column.getIsSorted()
                  const content = <table.FlexRender header={header} />
                  return (
                    <TableHead key={header.id} aria-sort={sorted ? (sorted === 'desc' ? 'descending' : 'ascending') : undefined}>
                      {header.column.getCanSort() ? (
                        <button
                          type="button" onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex items-center gap-1 hover:underline"
                        >
                          {content}
                          {sorted === 'asc' && <ArrowUp aria-hidden className="size-3.5" />}
                          {sorted === 'desc' && <ArrowDown aria-hidden className="size-3.5" />}
                        </button>
                      ) : content}
                    </TableHead>
                  )
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.map((row) => (
              <Fragment key={row.id}>
                <TableRow>
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id} className="align-top whitespace-normal tabular-nums">
                      <table.FlexRender cell={cell} />
                    </TableCell>
                  ))}
                </TableRow>
                {row.getIsExpanded() && row.getCanExpand() && (
                  <TableRow className="hover:bg-transparent">
                    <TableCell colSpan={row.getVisibleCells().length} className="bg-muted/30 p-0 pl-6 whitespace-normal">
                      <Episodes titleId={row.original.id} query={filterQuery} total={row.original.file_count} />
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            ))}
            {data && data.items.length === 0 && (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={columns.length} className="h-32 text-center whitespace-normal text-muted-foreground">
                  {isDefaultView
                    ? 'Nothing needs attention. Choose “Show all” to see every title.'
                    : 'No title matches these filters.'}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
      {pages > 1 && (
        <nav aria-label="Pages" className="flex items-center justify-end gap-3 text-sm tabular-nums">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => goTo(page - 1)}>Previous</Button>
          Page {number(page)} of {number(pages)}
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => goTo(page + 1)}>Next</Button>
        </nav>
      )}
    </div>
  )
}
