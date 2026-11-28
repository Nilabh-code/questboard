/** Theme state: explicit choice wins, otherwise follow the OS preference. */

export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'qb-theme'

function isTheme(value: string | null): value is Theme {
  return value === 'light' || value === 'dark'
}

export function getTheme(): Theme {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (isTheme(stored)) return stored
  } catch {
    // Private browsing can deny storage; fall through to the OS preference.
  }
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
    return 'dark'
  }
  return 'light'
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    'content',
    theme === 'dark' ? '#111719' : '#101415',
  )
  try {
    localStorage.setItem(STORAGE_KEY, theme)
  } catch {
    // The applied theme still works for this page view.
  }
  window.dispatchEvent(new Event('qb-theme-change'))
}

export function toggleTheme(): Theme {
  const next: Theme = getTheme() === 'dark' ? 'light' : 'dark'
  applyTheme(next)
  return next
}
