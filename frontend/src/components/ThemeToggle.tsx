/** Persistent, accessible light/dark switch. */
import { useEffect, useState } from 'react'
import { getTheme, toggleTheme, type Theme } from '../lib/theme'

export default function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(getTheme)

  useEffect(() => {
    const sync = () => setTheme(getTheme())
    window.addEventListener('qb-theme-change', sync)
    return () => window.removeEventListener('qb-theme-change', sync)
  }, [])

  const next = theme === 'dark' ? 'light' : 'dark'

  return (
    <button
      type="button"
      className="qb-theme"
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
      onClick={() => toggleTheme()}
    >
      <span aria-hidden="true" className="qb-theme-mark" data-theme={theme} />
      {next === 'dark' ? 'Dark' : 'Light'}
    </button>
  )
}
