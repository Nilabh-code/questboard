import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test } from 'vitest'
import ThemeToggle from '../components/ThemeToggle'
import { applyTheme, getTheme, toggleTheme } from '../lib/theme'

beforeEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
})

test('theme defaults to light without a stored choice or OS preference', () => {
  expect(getTheme()).toBe('light')
})

test('applyTheme persists and marks the document', () => {
  applyTheme('dark')
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem('qb-theme')).toBe('dark')
})

test('toggleTheme flips the stored theme', () => {
  applyTheme('light')
  expect(toggleTheme()).toBe('dark')
  expect(getTheme()).toBe('dark')
})

test('toggle button switches to the opposite theme', () => {
  applyTheme('light')
  render(<ThemeToggle />)
  fireEvent.click(screen.getByRole('button', { name: /switch to dark theme/i }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(screen.getByRole('button', { name: /switch to light theme/i })).toBeTruthy()
})
