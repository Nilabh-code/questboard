/** Support both root hosting and the /questboard Tailscale Funnel path. */

export function getBasePath(): string {
  const path = typeof window === 'undefined' ? '' : window.location.pathname
  return path === '/questboard' || path.startsWith('/questboard/') ? '/questboard' : ''
}

export function withBase(path: string): string {
  return `${getBasePath()}${path}`
}
