import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { HistogramResponse } from '../api'
import TimelineChart from './TimelineChart'

const data: HistogramResponse = {
  interval: '15m',
  buckets: [
    { start: '2008-11-09T20:30:00', total: 10, levels: { INFO: 7, WARN: 2, ERROR: 1 }, flagged: 3 },
    { start: '2008-11-09T20:45:00', total: 0, levels: {}, flagged: 1 },
    { start: '2008-11-09T21:00:00', total: 5, levels: { INFO: 5 }, flagged: 0 },
  ],
}

afterEach(() => vi.unstubAllGlobals())

describe('Timeline chart', () => {
  it('US-5-T-3 AC1 plots the returned counts against a shared zero baseline and UTC times', () => {
    render(<TimelineChart data={data} />)
    expect(screen.getByLabelText('Total lines')).toHaveAttribute('points', '52,48 414,216 776,132')
    expect(screen.getByLabelText('WARN lines')).toHaveAttribute('points', '52,182.4 414,216 776,216')
    expect(screen.getByLabelText('ERROR lines')).toHaveAttribute('points', '52,199.2 414,216 776,216')
    expect(screen.getByText('20:30')).toBeVisible()
    expect(screen.getByRole('group', { name: /Log activity over time/ })).toHaveAccessibleName(/All times are UTC/)
    expect(screen.getByText('0', { selector: '.timeline-axis text' })).toBeVisible()
  })

  it('US-5-T-3 AC1 renders a visible single zero bucket without invalid coordinates', () => {
    const { container } = render(<TimelineChart data={{ interval: '1m', buckets: [data.buckets[1]] }} />)
    expect(container.querySelectorAll('g.timeline-total circle')).toHaveLength(1)
    expect(screen.getByLabelText('Total lines')).toHaveAttribute('points', '414,216')
    expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
  })

  it('US-5-T-3 AC2 marks only positive known counts, including zero-line buckets', () => {
    // Markers are strip cells since US-9-T-2 (they were diamonds); still one per bucket with flagged blocks.
    const { container, rerender } = render(<TimelineChart data={data} />)
    expect(container.querySelectorAll('rect.timeline-flag')).toHaveLength(2)
    expect(screen.getByLabelText('3 flagged blocks at 2008-11-09 20:30:00 UTC')).toHaveAttribute('x', '52')
    expect(Number(screen.getByLabelText('1 flagged block at 2008-11-09 20:45:00 UTC').getAttribute('x'))).toBeCloseTo(414 - 12)
    expect(screen.queryByText(/Anomaly markers unavailable/)).not.toBeInTheDocument()
    rerender(<TimelineChart data={{ ...data, buckets: [{ ...data.buckets[0], flagged: undefined }, data.buckets[1]] }} />)
    expect(screen.getByText(/Anomaly markers unavailable/)).toBeVisible()
    expect(container.querySelectorAll('rect.timeline-flag')).toHaveLength(1)
  })

  it('US-5-T-3 AC3 makes every bucket keyboard focusable and shows identical pointer and focus details', () => {
    render(<TimelineChart data={data} />)
    const buckets = screen.getAllByRole('img')
    expect(buckets).toHaveLength(3)
    buckets.forEach((bucket) => expect(bucket).toHaveAttribute('tabindex', '0'))
    const details = document.querySelector('.timeline-details')!
    fireEvent.focus(buckets[0])
    const focusText = details.textContent
    expect(focusText).toBe('2008-11-09 20:30:00 UTC · Total 10 · WARN 2 · ERROR 1 · 3 flagged blocks')
    fireEvent.blur(buckets[0])
    fireEvent.mouseEnter(buckets[0])
    expect(details.textContent).toBe(focusText)
    fireEvent.mouseLeave(buckets[0])
    expect(details).toHaveTextContent('Hover over or focus')
    fireEvent.focus(buckets[1])
    fireEvent.mouseEnter(buckets[0])
    fireEvent.mouseLeave(buckets[0])
    expect(details).toHaveTextContent('Total 0 · WARN 0 · ERROR 0 · 1 flagged block')
  })

  it('US-5-T-3 AC9 responds to phone width and distinguishes series through patterns and theme classes', () => {
    let resize!: ResizeObserverCallback
    const disconnect = vi.fn()
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: ResizeObserverCallback) { resize = callback }
      observe() {}
      disconnect = disconnect
    })
    const { container, unmount } = render(<TimelineChart data={data} />)
    act(() => resize([{ contentRect: { width: 266 } } as ResizeObserverEntry], {} as ResizeObserver))
    expect(container.querySelector('.timeline-chart')).toHaveAttribute('viewBox', '0 0 266 260')
    expect(screen.queryByText('20:45')).not.toBeInTheDocument()
    expect(screen.getByLabelText('WARN lines').parentElement).toHaveAttribute('stroke-dasharray', '8 4')
    expect(screen.getByLabelText('ERROR lines').parentElement).toHaveAttribute('stroke-dasharray', '2 4')
    expect(screen.getByLabelText('Total lines').parentElement).toHaveClass('timeline-total')
    expect(screen.getByLabelText('Timeline series')).toHaveTextContent('TotalWARNERROR')
    unmount()
    expect(disconnect).toHaveBeenCalledOnce()
  })
})
