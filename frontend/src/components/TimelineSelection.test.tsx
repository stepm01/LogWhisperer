import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistogramResponse } from '../api'
import TimelineChart from './TimelineChart'

const data: HistogramResponse = { interval: '15m', buckets: [
  { start: '2008-11-09T20:30:00', total: 10, levels: { INFO: 10 } },
  { start: '2008-11-09T20:45:00', total: 0, levels: {} },
  { start: '2008-11-09T21:00:00', total: 5, levels: { INFO: 5 } },
] }
const bounds = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 260, width: 800, height: 260, toJSON: () => ({}) }

beforeEach(() => {
  // jsdom doesn't supply PointerEvent's pointer identity fields in every version.
  vi.stubGlobal('PointerEvent', class extends MouseEvent {
    pointerId: number
    isPrimary: boolean
    constructor(type: string, init: PointerEventInit = {}) {
      super(type, init)
      this.pointerId = init.pointerId ?? 1
      this.isPrimary = init.isPrimary ?? true
    }
  })
  vi.spyOn(SVGSVGElement.prototype, 'getBoundingClientRect').mockReturnValue(bounds)
})
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

function plot() { return screen.getByRole('group', { name: /Log activity over time/ }) }
function down(x: number) { fireEvent.pointerDown(plot(), { clientX: x, clientY: 100, button: 0, pointerId: 1, isPrimary: true }) }
function move(x: number) { fireEvent.pointerMove(plot(), { clientX: x, clientY: 100, pointerId: 1 }) }
function up(x: number) { fireEvent.pointerUp(plot(), { clientX: x, clientY: 100, pointerId: 1 }) }

describe('Timeline selection', () => {
  it('US-5-T-4 AC2 previews without committing and applies a reverse drag once on release', () => {
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    down(414)
    move(52)
    expect(screen.getByLabelText('Range preview')).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('20:30 – 2008-11-09 20:59 UTC')
    expect(select).not.toHaveBeenCalled()
    up(52)
    expect(select).toHaveBeenCalledExactlyOnceWith({ start: '2008-11-09T20:30', end: '2008-11-09T20:59' })
    up(52)
    expect(select).toHaveBeenCalledOnce()
    expect(screen.queryByLabelText('Range preview')).not.toBeInTheDocument()
  })

  it('US-5-T-4 AC2 clamps releases outside the plot and supports a single-bucket click', () => {
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    down(414)
    up(2000)
    expect(select).toHaveBeenLastCalledWith({ start: '2008-11-09T20:45', end: '2008-11-09T21:14' })
    down(414)
    up(-500)
    expect(select).toHaveBeenLastCalledWith({ start: '2008-11-09T20:30', end: '2008-11-09T20:59' })
    down(414)
    up(414)
    expect(select).toHaveBeenLastCalledWith({ start: '2008-11-09T20:45', end: '2008-11-09T20:59' })
  })

  it.each(['Escape', 'pointerCancel', 'lostPointerCapture'])('US-5-T-4 AC3 discards an unfinished pointer selection on %s', (cause) => {
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    down(52)
    move(776)
    if (cause === 'Escape') fireEvent.keyDown(plot(), { key: 'Escape' })
    else fireEvent[cause as 'pointerCancel' | 'lostPointerCapture'](plot(), { pointerId: 1 })
    up(776)
    expect(select).not.toHaveBeenCalled()
    expect(screen.queryByLabelText('Range preview')).not.toBeInTheDocument()
  })

  it('US-5-T-4 AC3 ignores secondary buttons and unrelated pointers without overwriting the active drag', () => {
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    fireEvent.pointerDown(plot(), { clientX: 414, clientY: 100, button: 2, isPrimary: true })
    fireEvent.pointerDown(plot(), { clientX: 414, clientY: 100, button: 0, isPrimary: false })
    down(30) // outside plot
    expect(screen.queryByLabelText('Range preview')).not.toBeInTheDocument()
    down(52)
    fireEvent.pointerDown(plot(), { clientX: 414, clientY: 100, pointerId: 2, button: 0, isPrimary: true })
    fireEvent.pointerMove(plot(), { clientX: 414, clientY: 100, pointerId: 2 })
    fireEvent.pointerUp(plot(), { clientX: 414, clientY: 100, pointerId: 2 })
    expect(select).not.toHaveBeenCalled()
    up(776)
    expect(select).toHaveBeenCalledExactlyOnceWith({ start: '2008-11-09T20:30', end: '2008-11-09T21:14' })
  })

  it('US-5-T-4 AC4 supports keyboard range confirmation, cancellation and normal bucket details', () => {
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    fireEvent.focus(plot())
    fireEvent.keyDown(plot(), { key: 'End' })
    fireEvent.keyDown(plot(), { key: ' ' })
    fireEvent.keyDown(plot(), { key: 'ArrowLeft' })
    expect(screen.getByRole('status')).toHaveTextContent('20:45 – 2008-11-09 21:14')
    expect(select).not.toHaveBeenCalled()
    fireEvent.keyDown(plot(), { key: 'Enter' })
    expect(select).toHaveBeenCalledExactlyOnceWith({ start: '2008-11-09T20:45', end: '2008-11-09T21:14' })
    fireEvent.keyDown(plot(), { key: 'Home' })
    fireEvent.keyDown(plot(), { key: 'Enter' })
    fireEvent.keyDown(plot(), { key: 'ArrowRight' })
    fireEvent.keyDown(plot(), { key: 'Escape' })
    expect(select).toHaveBeenCalledOnce()
    expect(screen.queryByLabelText('Range preview')).not.toBeInTheDocument()
    fireEvent.focus(screen.getAllByRole('img')[1])
    expect(document.querySelector('.timeline-details')).toHaveTextContent('20:45:00 UTC · Total 0')
    expect(plot()).toHaveAccessibleDescription(/Escape to cancel/)
  })

  it('US-5-T-4 AC6 renders applied and one-sided ranges without rewriting their minute bounds', () => {
    const select = vi.fn()
    const { rerender } = render(<TimelineChart data={data} range={{ start: '2008-11-09T20:37', end: '2008-11-09T20:50' }} onSelectRange={select} />)
    expect(screen.getByLabelText('Applied time range')).toHaveAttribute('x', '52')
    expect(screen.getByLabelText('Applied time range')).toHaveAttribute('width', '543')
    rerender(<TimelineChart data={data} range={{ start: '2008-11-09T20:45', end: '' }} onSelectRange={select} />)
    expect(screen.getByLabelText('Applied time range')).toHaveAttribute('x', '233')
    expect(select).not.toHaveBeenCalled()
  })

  it('US-5-T-4 AC8 selects a single empty bucket with missing anomaly counts and has no empty plot', () => {
    const select = vi.fn()
    const { rerender } = render(<TimelineChart data={{ ...data, buckets: [data.buckets[1]] }} onSelectRange={select} />)
    down(414)
    up(414)
    expect(select).toHaveBeenCalledExactlyOnceWith({ start: '2008-11-09T20:45', end: '2008-11-09T20:59' })
    expect(screen.getByText(/Anomaly markers unavailable/)).toBeVisible()
    rerender(<TimelineChart data={{ ...data, buckets: [] }} onSelectRange={select} />)
    expect(screen.queryByRole('group', { name: /Log activity over time/ })).not.toBeInTheDocument()
  })

  it('US-5-T-4 AC9 selects the same UTC range with phone geometry and exposes a bordered preview and keyboard focus', () => {
    let resize!: ResizeObserverCallback
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: ResizeObserverCallback) { resize = callback }
      observe() {}
      disconnect() {}
    })
    vi.mocked(SVGSVGElement.prototype.getBoundingClientRect).mockReturnValue({ ...bounds, width: 266, right: 266 })
    const select = vi.fn()
    render(<TimelineChart data={data} onSelectRange={select} />)
    act(() => resize([{ contentRect: { width: 266 } } as ResizeObserverEntry], {} as ResizeObserver))
    expect(plot()).toHaveAttribute('viewBox', '0 0 266 260')
    down(52)
    move(242)
    const preview = screen.getByLabelText('Range preview')
    expect(preview).toHaveClass('timeline-selection', 'timeline-preview')
    expect(preview).toHaveAttribute('width', '190')
    expect(plot()).toHaveAttribute('tabindex', '0')
    up(242)
    expect(select).toHaveBeenCalledExactlyOnceWith({ start: '2008-11-09T20:30', end: '2008-11-09T21:14' })
  })
})
