import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes } from 'react-router'
import { DocsLink } from '@/components/docs-link'
import { GitHubLink } from '@/components/github-link'
import { Logo } from '@/components/logo'
import { ScanStatus } from '@/components/scan-status'
import { ThemeMenu } from '@/components/theme-menu'
import { useRefreshOnScanChange } from '@/lib/api'
import { cn } from '@/lib/utils'
import { FilePage } from '@/pages/file'
import { HistoryPage, ScanPage } from '@/pages/history'
import { OverviewPage } from '@/pages/overview'
import { QueuePage } from '@/pages/queue'
import { SettingsPage } from '@/pages/settings'
import { TitlesPage } from '@/pages/titles'

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 1000 } } })
const PAGES = [['/', 'Overview'], ['/titles', 'Titles'], ['/history', 'History'], ['/settings', 'Settings']]

function Layout() {
  useRefreshOnScanChange()
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
      <header className="mb-6 flex flex-wrap items-center gap-x-2 gap-y-2 sm:gap-x-8 border-b py-4">
        <Link to="/" aria-label="Babelcue home" className="rounded-md"><Logo /></Link>
        <nav aria-label="Main" className="flex gap-3 text-sm sm:gap-5">
          {PAGES.map(([to, name]) => (
            <NavLink
              key={to} to={to} end={to === '/'}
              className={cn(
                'text-muted-foreground hover:text-foreground aria-[current=page]:font-medium aria-[current=page]:text-foreground',
                to === '/history' && 'max-sm:hidden', // no room; the overview links to it
              )}
            >
              {name}
            </NavLink>
          ))}
        </nav>
        <div className="ml-auto flex sm:gap-1"><ScanStatus /><DocsLink /><GitHubLink /><ThemeMenu /></div>
      </header>
      <main><Outlet /></main>
    </div>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<OverviewPage />} />
            <Route path="titles" element={<TitlesPage />} />
            <Route path="files/:id" element={<FilePage />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="history/:run" element={<ScanPage />} />
            <Route path="queue" element={<QueuePage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<p>This page does not exist. <Link to="/" className="underline">Go to the overview</Link></p>} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
