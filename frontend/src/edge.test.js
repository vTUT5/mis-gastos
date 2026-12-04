import { describe, expect, it } from 'vitest'
import { formatCLP, formatPercent, parseCLP } from './format'
import {
  budgetAlerts,
  budgetStatusText,
  categoryUpdatedMessage,
  changeSentence,
  ruleForgottenMessage,
  selectChanges,
  summarizeNames,
} from './insights'

const norm = (s) => s.replace(/\s/g, ' ')

describe('parseCLP edge cases', () => {
  it.each([
    ['$50.000', 50000],
    ['$ 50.000', 50000],
    [' 50000 ', 50000],
    ['\t50000\n', 50000],
    ['50.000.000', 50000000],
    ['0', 0],
    ['007', 7],
    [50000, 50000],
    ['1.234', 1234],
  ])('parses %j -> %j', (input, expected) => {
    expect(parseCLP(input)).toBe(expected)
  })

  it.each([
    ['50,000'],
    ['1.234,56'],
    ['1,234.56'],
    [''],
    ['   '],
    ['$'],
    ['abc'],
    ['-5000'],
    ['+5000'],
    ['-0'],
    ['12.34'],
    ['1234.567'],
    ['.500'],
    ['50.'],
    ['1..000'],
    ['1e3'],
    ['0x10'],
    ['5 0 0 0 0'.replace(/ /g, 'x')],
    [undefined],
    [null],
    [NaN],
    [{}],
    [-5000],
    [1.5],
  ])('rejects %j', (input) => {
    expect(parseCLP(input)).toBeNull()
  })

  it('treats inner spaces as ignorable (documented behaviour of the \\s strip)', () => {
    expect(parseCLP('5 0 000')).toBe(50000)
  })

  it('does not accept non-ASCII digits', () => {
    expect(parseCLP('٥٠٠٠')).toBeNull()
  })

  it('zero is returned as 0 (callers must reject it with a falsy check)', () => {
    expect(parseCLP('0')).toBe(0)
    expect(parseCLP('0.000')).toBe(0)
  })

  it('returns a safe integer for amounts up to the API limit (1.000.000.000)', () => {
    expect(parseCLP('1.000.000.000')).toBe(1_000_000_000)
    expect(Number.isSafeInteger(parseCLP('1.000.000.001'))).toBe(true)
  })
})

describe('changeSentence edge cases', () => {
  it('change_pct null with current > 0 means new spending', () => {
    const t = changeSentence({ category: 'Salud', current: 5000, previous: 0, change_pct: null })
    expect(norm(t)).toBe('Gastaste $5.000 en Salud; el mes pasado no tuviste gastos en esa categoría.')
  })

  it('change_pct undefined behaves like null', () => {
    const t = changeSentence({ category: 'Salud', current: 5000, previous: 0 })
    expect(norm(t)).toContain('el mes pasado no tuviste gastos')
  })

  it('previous 0 wins even if change_pct is numeric', () => {
    const t = changeSentence({ category: 'Salud', current: 5000, previous: 0, change_pct: 0 })
    expect(norm(t)).toContain('el mes pasado no tuviste gastos')
  })

  it('current 0 takes priority over null change_pct', () => {
    const t = changeSentence({ category: 'Comida', current: 0, previous: 12000, change_pct: null })
    expect(norm(t)).toBe('Este mes no gastaste en Comida; el mes pasado gastaste $12.000.')
  })

  it('current 0 and previous 0 does not crash', () => {
    const t = changeSentence({ category: 'X', current: 0, previous: 0, change_pct: null })
    expect(typeof t).toBe('string')
    expect(norm(t)).toContain('$0')
  })

  it('negative diff uses "menos" and the absolute percentage (no minus sign)', () => {
    const t = changeSentence({ category: 'Comida', current: 10000, previous: 40000, change_pct: -75, diff: -30000 })
    expect(norm(t)).toBe('Este mes gastaste $10.000 en Comida, 75% menos que el mes pasado.')
    expect(t).not.toContain('-')
  })

  it('zero percent change reads as "0% más" (no crash)', () => {
    const t = changeSentence({ category: 'Comida', current: 10000, previous: 10000, change_pct: 0 })
    expect(norm(t)).toBe('Este mes gastaste $10.000 en Comida, 0% más que el mes pasado.')
  })

  it('decimal percentages use es-CL comma', () => {
    const t = changeSentence({ category: 'Comida', current: 12345, previous: 10000, change_pct: 23.5 })
    expect(norm(t)).toContain('23,5% más')
  })

  it('large amounts and percentages keep thousands separators', () => {
    const t = changeSentence({
      category: 'Viajes', current: 1_250_000_000, previous: 1000, change_pct: 124999900,
    })
    expect(norm(t)).toContain('$1.250.000.000')
    expect(norm(t)).toContain('124.999.900%')
  })

  it('large amount when spending dropped to zero', () => {
    const t = changeSentence({ category: 'Viajes', current: 0, previous: 999_999_999, change_pct: -100 })
    expect(norm(t)).toContain('$999.999.999')
  })

  it('category with special characters is preserved verbatim', () => {
    const t = changeSentence({ category: 'Ñandú & <Co>', current: 1000, previous: 500, change_pct: 100 })
    expect(t).toContain('Ñandú & <Co>')
  })
})

describe('summarizeNames sizes', () => {
  it.each([
    [[], ''],
    [['A'], 'A'],
    [['A', 'B'], 'A y B'],
    [['A', 'B', 'C'], 'A, B y C'],
    [['A', 'B', 'C', 'D'], 'A, B, C y 1 más'],
    [['A', 'B', 'C', 'D', 'E'], 'A, B, C y 2 más'],
  ])('%j -> %j', (names, expected) => {
    expect(summarizeNames(names)).toBe(expected)
  })

  it('honours a custom `shown`', () => {
    expect(summarizeNames(['A', 'B', 'C', 'D', 'E'], 2)).toBe('A, B y 3 más')
    expect(summarizeNames(['A', 'B'], 1)).toBe('A y 1 más')
  })

  it('does not mutate the input array', () => {
    const names = ['A', 'B', 'C', 'D']
    summarizeNames(names)
    expect(names).toEqual(['A', 'B', 'C', 'D'])
  })
})

describe('selectChanges edge cases', () => {
  it('keeps exactly the 1000 threshold and negative diffs by absolute value', () => {
    const out = selectChanges([
      { category: 'A', diff: 999 },
      { category: 'B', diff: -1000 },
      { category: 'C', diff: 1000 },
    ])
    expect(out.map((c) => c.category)).toEqual(['B', 'C'])
  })
  it('respects max = 0 and null input', () => {
    expect(selectChanges([{ category: 'A', diff: 5000 }], 0)).toEqual([])
    expect(selectChanges(null)).toEqual([])
    expect(selectChanges([])).toEqual([])
  })
})

describe('budget text edge cases', () => {
  it('over budget by exactly one peso', () => {
    expect(norm(budgetStatusText({ status: 'over', percentage: 100, spent: 10001, limit: 10000, remaining: -1 }))).toBe(
      'Te pasaste por $1',
    )
  })
  it('exactly 100% is not "over"', () => {
    expect(norm(budgetStatusText({ status: 'warning', percentage: 100, spent: 10000, limit: 10000, remaining: 0 }))).toBe(
      '100% · quedan $0',
    )
  })
  it('zero spent', () => {
    expect(norm(budgetStatusText({ status: 'ok', percentage: 0, spent: 0, limit: 5000, remaining: 5000 }))).toBe(
      '0% · quedan $5.000',
    )
  })
  it('alerts: preserves order inside the same status and ignores unknown statuses', () => {
    const alerts = budgetAlerts([
      { category: 'B', status: 'warning', percentage: 90, spent: 9, limit: 10 },
      { category: 'A', status: 'warning', percentage: 81, spent: 8, limit: 10 },
      { category: 'Z', status: 'weird', percentage: 0, spent: 0, limit: 10 },
      { category: 'O', status: 'over', percentage: 150, spent: 15, limit: 10 },
    ])
    expect(alerts.map((a) => a.category)).toEqual(['O', 'B', 'A'])
  })
  it('alerts do not mutate the input', () => {
    const input = [
      { category: 'W', status: 'warning', percentage: 90, spent: 9, limit: 10 },
      { category: 'O', status: 'over', percentage: 150, spent: 15, limit: 10 },
    ]
    budgetAlerts(input)
    expect(input.map((b) => b.category)).toEqual(['W', 'O'])
  })
})

describe('message edge cases', () => {
  it('plural for 0 movements', () => {
    expect(categoryUpdatedMessage({ merchant: 'X', category: 'Y', updated_count: 0 })).toContain(
      '0 movimientos de X ahora son Y',
    )
  })
  it('forgotten rule singular / zero', () => {
    expect(ruleForgottenMessage('X', 1)).toBe('X volvió a clasificarse automáticamente (1 movimiento)')
    expect(ruleForgottenMessage('X', 0)).toBe('X volvió a clasificarse automáticamente (0 movimientos)')
  })
})

describe('format helpers edge cases', () => {
  it('formatCLP negatives and big numbers', () => {
    expect(norm(formatCLP(-12300))).toContain('12.300')
    expect(norm(formatCLP(1_000_000_000))).toBe('$1.000.000.000')
  })
  it('formatPercent small and negative', () => {
    expect(formatPercent(0)).toBe('0%')
    expect(formatPercent(0.04)).toBe('0%')
    expect(formatPercent(99.95)).toBe('100%')
  })
})
