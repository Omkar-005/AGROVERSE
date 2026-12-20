// @vitest-environment jsdom
/** The language control is a dropdown that lists all three languages and switches the app. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { LanguageSwitcher } from './LanguageSwitcher'
import { AuthProvider } from '../lib/auth'
import i18n from '../lib/i18n'

beforeEach(async () => { localStorage.clear(); await i18n.changeLanguage('mr') })
afterEach(cleanup)

function mount() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><AuthProvider><LanguageSwitcher /></AuthProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('language dropdown', () => {
  it('is one select listing the three languages in their own scripts, showing the current one', () => {
    mount()
    const select = screen.getByLabelText(i18n.t('language.label')) as HTMLSelectElement
    expect(select.tagName).toBe('SELECT') // presence first: a dropdown, not buttons
    expect([...select.options].map((o) => o.textContent)).toEqual(['मराठी', 'हिन्दी', 'English'])
    expect(select.value).toBe('mr')
    expect(document.querySelectorAll('[role="radio"]')).toHaveLength(0)
    expect(select.className).toMatch(/min-h-\[44px\]/)
  })

  it('switches the whole app language when a language is chosen', async () => {
    mount()
    fireEvent.change(screen.getByLabelText(i18n.t('language.label')), { target: { value: 'hi' } })
    await waitFor(() => expect(i18n.language).toBe('hi'))
    expect((screen.getByLabelText(i18n.t('language.label')) as HTMLSelectElement).value).toBe('hi')
  })
})
