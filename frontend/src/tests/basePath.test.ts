import { afterEach, expect, test } from 'vitest'
import { getBasePath, withBase } from '../lib/basePath'

const original = window.location.pathname

afterEach(() => {
  window.history.replaceState({}, '', original)
})

test('base path is empty at the site root', () => {
  window.history.replaceState({}, '', '/dashboard')
  expect(getBasePath()).toBe('')
  expect(withBase('/api/health')).toBe('/api/health')
})

test('base path prefixes the funnel mount path', () => {
  window.history.replaceState({}, '', '/questboard/dashboard')
  expect(getBasePath()).toBe('/questboard')
  expect(withBase('/api/health')).toBe('/questboard/api/health')
})
