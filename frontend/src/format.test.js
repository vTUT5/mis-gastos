import { describe, expect, it } from 'vitest'
import { formatCLP, formatDate, formatMonth, formatMonthShort, formatPercent, parseCLP } from './format'

const norm = (s) => s.replace(/\s/g, ' ')

describe('formatCLP', () => {
  it('formats with thousands separators and no decimals', () => {
    expect(norm(formatCLP(1450000))).toBe('$1.450.000')
    expect(norm(formatCLP(4590))).toBe('$4.590')
  })
  it('handles zero, null and undefined', () => {
    expect(norm(formatCLP(0))).toBe('$0')
    expect(norm(formatCLP(null))).toBe('$0')
    expect(norm(formatCLP(undefined))).toBe('$0')
  })
  it('rounds decimals away', () => {
    expect(norm(formatCLP(1234.6))).toBe('$1.235')
  })
})

describe('formatDate', () => {
  it('converts ISO to dd-mm-yyyy', () => {
    expect(formatDate('2026-11-03')).toBe('03-11-2026')
  })
})

describe('formatMonth', () => {
  it('returns Spanish month name', () => {
    expect(formatMonth('2026-11')).toBe('noviembre 2026')
    expect(formatMonth('2026-01')).toBe('enero 2026')
  })
})

describe('formatPercent', () => {
  it('formats with one decimal at most', () => {
    expect(formatPercent(12.34)).toBe('12,3%')
    expect(formatPercent(100)).toBe('100%')
  })
})

describe('formatMonthShort', () => {
  it('returns abbreviated month and year', () => {
    expect(formatMonthShort('2026-11')).toBe('nov 2026')
    expect(formatMonthShort('2026-09')).toBe('sep 2026')
  })
})

describe('parseCLP', () => {
  it('parses plain and dotted amounts', () => {
    expect(parseCLP('50000')).toBe(50000)
    expect(parseCLP('50.000')).toBe(50000)
    expect(parseCLP('1.250.000')).toBe(1250000)
  })
  it('ignores currency symbol and spaces', () => {
    expect(parseCLP('$ 50.000')).toBe(50000)
    expect(parseCLP(' 7500 ')).toBe(7500)
  })
  it('returns null for invalid input', () => {
    expect(parseCLP('')).toBeNull()
    expect(parseCLP('abc')).toBeNull()
    expect(parseCLP('50,5')).toBeNull()
    expect(parseCLP('-100')).toBeNull()
    expect(parseCLP('12.34')).toBeNull()
    expect(parseCLP(null)).toBeNull()
  })
})
