export type Theme = 'system' | 'light' | 'dark'

const KEY = 'babelcue.theme' // index.html reads it too, to avoid a flash while loading
const systemDark = window.matchMedia('(prefers-color-scheme: dark)')
let theme = stored()

function stored(): Theme {
  try {
    const value = localStorage.getItem(KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch {
    return 'system' // storage can be blocked
  }
}

function apply() {
  const dark = theme === 'dark' || (theme === 'system' && systemDark.matches)
  document.documentElement.classList.toggle('dark', dark)
}

export const currentTheme = () => theme

export function setTheme(next: Theme) {
  theme = next
  apply()
  try {
    if (next === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, next)
  } catch {
    // Without storage the choice lasts until the page is reloaded.
  }
}

/** Apply the theme now, and follow the system while "System" is chosen. */
export function startTheme() {
  apply()
  systemDark.addEventListener('change', apply)
}
