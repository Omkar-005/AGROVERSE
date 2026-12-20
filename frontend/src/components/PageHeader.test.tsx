// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { PageHeader } from './PageHeader'

afterEach(cleanup)

describe('PageHeader', () => {
  it('puts a thumbAction in a floating, thumb-reach wrapper on phones, rendered once', () => {
    render(<PageHeader title="Farms" action={<button>Add a farm</button>} thumbAction />)
    expect(screen.getByRole('heading', { name: 'Farms' })).toBeTruthy() // presence first
    expect(screen.getAllByRole('button', { name: 'Add a farm' })).toHaveLength(1)
    expect(screen.getByTestId('thumb-action').className).toMatch(/fixed/)
    expect(screen.getByTestId('thumb-action').className).toMatch(/md:static/)
  })
  it('leaves an ordinary action in the header, not floating', () => {
    render(<PageHeader title="Order" action={<span>Confirmed</span>} />)
    expect(screen.getByText('Confirmed')).toBeTruthy()
    expect(screen.queryByTestId('thumb-action')).toBeNull()
  })
})
