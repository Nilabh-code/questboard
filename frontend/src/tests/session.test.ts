import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import {
  AUTH_CHANGED_EVENT,
  clearAccessToken,
  clearUserId,
  getAccessToken,
  getUserId,
  setAccessToken,
  setUserId,
} from '../lib/session'

beforeEach(() => localStorage.clear())
afterEach(() => localStorage.clear())

test('the app token uses a production storage key and announces changes', () => {
  const changed = vi.fn()
  window.addEventListener(AUTH_CHANGED_EVENT, changed)

  expect(getAccessToken()).toBeNull()
  setAccessToken('backend-issued-token')
  expect(getAccessToken()).toBe('backend-issued-token')
  expect(localStorage.getItem('questboard.access_token')).toBe('backend-issued-token')
  expect(changed).toHaveBeenCalledTimes(1)

  clearAccessToken()
  expect(getAccessToken()).toBeNull()
  expect(localStorage.getItem('questboard.access_token')).toBeNull()
  expect(changed).toHaveBeenCalledTimes(2)

  window.removeEventListener(AUTH_CHANGED_EVENT, changed)
})

test('the user id is stored beside the token without emitting auth events', () => {
  const changed = vi.fn()
  window.addEventListener(AUTH_CHANGED_EVENT, changed)

  setUserId('google-sub-123')
  expect(getUserId()).toBe('google-sub-123')
  expect(localStorage.getItem('questboard.user_id')).toBe('google-sub-123')
  clearUserId()
  expect(getUserId()).toBeNull()
  expect(changed).not.toHaveBeenCalled()

  window.removeEventListener(AUTH_CHANGED_EVENT, changed)
})
