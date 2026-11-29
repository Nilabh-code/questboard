/** One seam for external hand-offs, so tests can observe redirects safely. */
export function navigateToExternal(url: string): void {
  window.location.assign(url)
}
