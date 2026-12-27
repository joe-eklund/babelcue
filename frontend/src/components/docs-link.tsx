import { BookOpen } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button'

export const DOCS = 'https://docs.babelcue.com/'

export function DocsLink() {
  return (
    <a
      href={DOCS} target="_blank" rel="noreferrer"
      aria-label="Documentation" title="Documentation"
      className={buttonVariants({ variant: 'ghost', size: 'icon' })}
    >
      <BookOpen aria-hidden="true" />
    </a>
  )
}
