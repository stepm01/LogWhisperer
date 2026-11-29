import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { LogLine } from '../api'
import { NO_FILTERS } from '../logParams'
import FilterBar from './FilterBar'
import LogTable from './LogTable'

const line: LogLine = {
  file_id: 'file',
  line_no: 1,
  timestamp: '2005-06-03T15:42:50',
  pid: null,
  level: 'SEVERE',
  component: 'KERNEL',
  message: 'data TLB error interrupt',
  raw: 'original line',
  parsed: true,
  block_ids: ['bgl_node_R02-M1-N0-C:J12-U11'],
}

function levelClassOf(level: string): string {
  cleanup()
  render(<LogTable items={[{ ...line, level }]} />)
  return screen.getByRole('cell', { name: level }).className
}

describe('How a BGL level reads in the log table', () => {
  it('US-8-T-5 AC2 gives WARNING the warning style and SEVERE, FATAL and FAILURE the error style', () => {
    expect(levelClassOf('WARNING')).toBe('level level-warn')
    for (const level of ['SEVERE', 'FATAL', 'FAILURE']) {
      expect(levelClassOf(level)).toBe('level level-error')
    }
  })

  it('US-8-T-5 AC2 leaves the HDFS levels styled as they are today', () => {
    expect(levelClassOf('WARN')).toBe('level level-warn')
    expect(levelClassOf('ERROR')).toBe('level level-error')
    expect(levelClassOf('INFO')).toBe('level')
  })
})

function offered(): string[] {
  const search = screen.getByRole('search', { name: 'Filter lines' })
  return within(search)
    .getAllByRole('checkbox')
    .map((box) => box.closest('label')?.textContent?.trim() ?? '')
}

describe('The level filter follows the file', () => {
  it('US-8-T-5 AC4 offers the levels it is given, in order', () => {
    const levels = ['INFO', 'WARNING', 'SEVERE', 'FATAL']
    render(<FilterBar filters={NO_FILTERS} onChange={vi.fn()} levels={levels} />)
    expect(offered()).toEqual(levels)
  })

  it('US-8-T-5 AC4 offers the three HDFS levels when it is given none', () => {
    render(<FilterBar filters={NO_FILTERS} onChange={vi.fn()} />)
    expect(offered()).toEqual(['INFO', 'WARN', 'ERROR'])
    cleanup()
    render(<FilterBar filters={NO_FILTERS} onChange={vi.fn()} levels={[]} />)
    expect(offered()).toEqual(['INFO', 'WARN', 'ERROR'])
  })

  it('US-8-T-5 AC4 keeps a chosen level and reports it in the offered order', async () => {
    const onChange = vi.fn()
    render(
      <FilterBar
        filters={{ ...NO_FILTERS, levels: ['FATAL'] }}
        onChange={onChange}
        levels={['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE']}
      />,
    )
    const search = screen.getByRole('search', { name: 'Filter lines' })
    fireEvent.click(within(search).getByRole('checkbox', { name: 'SEVERE' }))
    await vi.waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ levels: ['SEVERE', 'FATAL'] })),
    )
  })
})
