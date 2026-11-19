import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { LogLine } from '../api'
import LogTable from './LogTable'

const line: LogLine = {
  file_id: 'example-file',
  line_no: 1,
  timestamp: '2008-11-09T20:35:18',
  pid: 143,
  level: 'INFO',
  component: 'dfs.DataNode$DataXceiver',
  message: 'Receiving block blk_1',
  raw: '081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block blk_1',
  parsed: true,
  block_ids: ['blk_1'],
}

describe('LogTable anomaly indicators', () => {
  it('Setup-125 labels a line belonging to a flagged block with its score', () => {
    render(<LogTable items={[line]} flagged={new Map([['blk_1', 0.85]])} />)

    const row = screen.getByRole('row', { name: /Receiving block blk_1/ })
    const indicator = within(row).getByText('Unusual 0.85')
    expect(indicator).toBeVisible()
    expect(indicator).toHaveAttribute('title', expect.stringContaining('flagged as unusual'))
  })

  it('Setup-125 leaves lines from other blocks without an anomaly label', () => {
    render(<LogTable items={[line]} flagged={new Map([['blk_2', 0.85]])} />)

    expect(screen.getByRole('cell', { name: 'Receiving block blk_1' })).toBeVisible()
    expect(screen.queryByText(/Unusual/)).not.toBeInTheDocument()
  })
})
