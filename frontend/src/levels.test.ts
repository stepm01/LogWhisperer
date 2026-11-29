import { describe, expect, it } from 'vitest'
import { chartSeries, formatOf, levelsForFormat, levelsInFile, severityOf, unitKindOf, unitNoun } from './levels'
import { readParams } from './logParams'

const HDFS = ['INFO', 'WARN', 'ERROR']
const BGL = ['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE']

describe('levels a format can produce', () => {
  it('US-8-T-5 AC1 offers the BGL levels in severity order for a BGL file', () => {
    expect(levelsForFormat('bgl')).toEqual(BGL)
  })

  it('US-8-T-5 AC1 keeps the three HDFS levels for HDFS and for an unknown format', () => {
    expect(levelsForFormat('hdfs')).toEqual(HDFS)
    expect(levelsForFormat('unknown')).toEqual(HDFS)
  })
})

describe('how severe a level reads', () => {
  it('US-8-T-5 AC2 reads WARNING as a warning and SEVERE, FATAL and FAILURE as errors', () => {
    expect(severityOf('WARNING')).toBe('warn')
    expect(severityOf('WARN')).toBe('warn')
    for (const level of ['SEVERE', 'ERROR', 'FATAL', 'FAILURE']) {
      expect(severityOf(level)).toBe('error')
    }
  })

  it('US-8-T-5 AC2 treats INFO, an unknown level and no level as ordinary', () => {
    expect(severityOf('INFO')).toBe('info')
    expect(severityOf('NOTICE')).toBe('info')
    expect(severityOf(null)).toBe('info')
  })
})

describe('which format scored the units', () => {
  it('US-8-T-5 AC3 tells HDFS blocks from BGL nodes', () => {
    expect(unitKindOf(['blk_1', 'blk_-2'])).toBe('hdfs')
    expect(unitKindOf(['bgl_node_R02-M1-N0-C:J12-U11'])).toBe('bgl')
  })

  it('US-8-T-5 AC3 calls an empty or mixed list unknown', () => {
    expect(unitKindOf([])).toBe('unknown')
    expect(unitKindOf(['blk_1', 'bgl_node_R02'])).toBe('unknown')
    expect(unitKindOf(['something else'])).toBe('unknown')
  })

  it('US-8-T-5 AC3 names a unit after its format', () => {
    expect(unitNoun('bgl')).toBe('node')
    expect(unitNoun('hdfs')).toBe('block')
    expect(unitNoun('unknown')).toBe('block')
  })
})

describe('the format the page works from', () => {
  it('US-8-T-5 AC5 uses what the upload reported', () => {
    expect(formatOf('bgl', [])).toBe('bgl')
    expect(formatOf('hdfs', ['bgl_node_R02'])).toBe('hdfs')
  })

  it('US-8-T-5 AC6 falls back to the scored unit IDs after a reload', () => {
    expect(formatOf(undefined, ['bgl_node_R02-M1'])).toBe('bgl')
    expect(formatOf(undefined, ['blk_7'])).toBe('hdfs')
  })

  it('US-8-T-5 AC7 stays unknown, and so on the HDFS levels, when neither says', () => {
    expect(formatOf(undefined, [])).toBe('unknown')
    expect(formatOf('unknown', [])).toBe('unknown')
    expect(levelsForFormat(formatOf(undefined, []))).toEqual(HDFS)
  })
})

function histogram(...levels: Record<string, number>[]) {
  return { buckets: levels.map((counts) => ({ levels: counts })) }
}

describe('the levels a file really contains', () => {
  it('US-8-T-5 AC9 reports the levels in the buckets, in severity order', () => {
    expect(levelsInFile(histogram({ INFO: 4, SEVERE: 1 }, { ERROR: 2, INFO: 1 }))).toEqual([
      'INFO',
      'SEVERE',
      'ERROR',
    ])
  })

  it('US-8-T-5 AC9 leaves out a level with no lines, and handles no buckets', () => {
    expect(levelsInFile(histogram({ INFO: 3, FAILURE: 0 }))).toEqual(['INFO'])
    expect(levelsInFile(histogram())).toEqual([])
    expect(levelsInFile(null)).toEqual([])
  })

  it('US-8-T-5 AC9 keeps a level it does not know, after the ones it does', () => {
    expect(levelsInFile(histogram({ NOTICE: 1, INFO: 1 }))).toEqual(['INFO', 'NOTICE'])
  })
})

describe('timeline series', () => {
  it('US-8-T-5 AC9 draws Total, WARN and ERROR for an HDFS file', () => {
    expect(chartSeries(HDFS).map((series) => series.key)).toEqual(['total', 'WARN', 'ERROR'])
  })

  it('US-8-T-5 AC9 draws the most severe warning and error level a BGL file has', () => {
    expect(chartSeries(BGL).map((series) => series.key)).toEqual(['total', 'WARNING', 'FAILURE'])
  })

  it('US-8-T-5 AC9 charts the most severe error level present, not the most severe BGL level', () => {
    // A BGL file with SEVERE and ERROR but no FAILURE must not chart FAILURE.
    const present = levelsInFile(histogram({ INFO: 9, SEVERE: 2, ERROR: 1 }))
    expect(chartSeries(present).map((series) => series.key)).toEqual(['total', 'ERROR'])
    expect(chartSeries(levelsInFile(histogram({ SEVERE: 2 }))).map((s) => s.key)).toEqual(['total', 'SEVERE'])
    expect(chartSeries(levelsInFile(histogram({ FATAL: 1, WARNING: 3 }))).map((s) => s.key)).toEqual([
      'total',
      'WARNING',
      'FATAL',
    ])
  })

  it('US-8-T-5 AC9 leaves out a group the file has no level for', () => {
    expect(chartSeries(['INFO']).map((series) => series.key)).toEqual(['total'])
    expect(chartSeries(['INFO', 'SEVERE']).map((series) => series.key)).toEqual(['total', 'SEVERE'])
  })

  it('US-8-T-5 AC9 styles each series by how severe it is', () => {
    const [, warn, error] = chartSeries(BGL)
    expect(warn.className).toBe('timeline-warn')
    expect(error.className).toBe('timeline-error')
    expect(warn.label).toBe('WARNING')
  })
})

describe('the URL', () => {
  it('US-8-T-5 AC8 keeps a BGL node and a BGL level', () => {
    const params = readParams('?block=bgl_node_R02-M1-N0-C:J12-U11&level=SEVERE&level=FAILURE')
    expect(params.block).toBe('bgl_node_R02-M1-N0-C:J12-U11')
    expect(params.filters.levels).toEqual(['SEVERE', 'FAILURE'])
  })

  it('US-8-T-5 AC8 still keeps an HDFS block and drops anything that is neither', () => {
    expect(readParams('?block=blk_-5').block).toBe('blk_-5')
    expect(readParams('?block=../etc/passwd').block).toBeNull()
    expect(readParams('?block=bgl_node_').block).toBeNull()
    expect(readParams('?level=NOPE').filters.levels).toEqual([])
  })
})
