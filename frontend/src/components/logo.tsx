import icon from '@/assets/brand/icon.svg'
import logoOnDark from '@/assets/brand/logo-on-dark.svg'
import logoOnLight from '@/assets/brand/logo-on-light.svg'

/** Copies of docs/babelcue-brand. The link around it carries the name, so alt is empty. */
export function Logo() {
  return (
    <>
      <img src={icon} alt="" width={32} height={32} className="size-8 sm:hidden" />
      <img src={logoOnLight} alt="" width={147} height={32} className="hidden h-8 w-auto sm:block dark:hidden" />
      <img src={logoOnDark} alt="" width={147} height={32} className="hidden h-8 w-auto sm:dark:block" />
    </>
  )
}
