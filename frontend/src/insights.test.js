import { describe, expect, it } from 'vitest'
import {
  budgetAlerts,
  budgetStatusText,
  categoryUpdatedMessage,
  RELATIVE_LABELS,
  categoryNameError,
  changeSentence,
  periodLabels,
  ruleKey,
  ruleKindLabel,
  splitSubscriptions,
  trimLeadingEmptyMonths,
  ruleForgottenMessage,
  selectChanges,
  summarizeNames,
} from './insights'

const norm = (s) => s.replace(/\s/g, ' ')

describe('changeSentence', () => {
  it('describes an increase', () => {
    const text = changeSentence({ category: 'Delivery', current: 85000, previous: 60714, change_pct: 40 })
    expect(norm(text)).toBe('Este mes gastaste $85.000 en Delivery, 40% más que el mes pasado.')
  })
  it('describes a decrease', () => {
    const text = changeSentence({ category: 'Comida', current: 30000, previous: 40000, change_pct: -25 })
    expect(norm(text)).toBe('Este mes gastaste $30.000 en Comida, 25% menos que el mes pasado.')
  })
  it('handles a category with no previous spending', () => {
    const text = changeSentence({ category: 'Salud', current: 20000, previous: 0, change_pct: null })
    expect(norm(text)).toBe('Gastaste $20.000 en Salud; el mes pasado no tuviste gastos en esa categoría.')
  })
  it('handles a category with no spending this month', () => {
    const text = changeSentence({ category: 'Salud', current: 0, previous: 20000, change_pct: -100 })
    expect(norm(text)).toBe('Este mes no gastaste en Salud; el mes pasado gastaste $20.000.')
  })
})

describe('selectChanges', () => {
  it('drops small differences and limits the count', () => {
    const changes = [
      { category: 'A', diff: 50000 },
      { category: 'B', diff: -500 },
      { category: 'C', diff: -20000 },
      { category: 'D', diff: 10000 },
      { category: 'E', diff: 5000 },
    ]
    expect(selectChanges(changes).map((c) => c.category)).toEqual(['A', 'C', 'D'])
  })
  it('handles missing input', () => {
    expect(selectChanges(undefined)).toEqual([])
  })
})

describe('summarizeNames', () => {
  it('handles different list sizes', () => {
    expect(summarizeNames(['Netflix'])).toBe('Netflix')
    expect(summarizeNames(['Netflix', 'Spotify'])).toBe('Netflix y Spotify')
    expect(summarizeNames(['Netflix', 'Spotify', 'Disney+'])).toBe('Netflix, Spotify y Disney+')
    expect(summarizeNames(['A', 'B', 'C', 'D', 'E'])).toBe('A, B, C y 2 más')
  })
})

describe('budgetStatusText', () => {
  it('shows percentage and remaining when within budget', () => {
    const text = budgetStatusText({ status: 'warning', percentage: 85, remaining: 7500, spent: 42500, limit: 50000 })
    expect(norm(text)).toBe('85% · quedan $7.500')
  })
  it('shows the excess when over budget', () => {
    const text = budgetStatusText({ status: 'over', percentage: 124.6, remaining: -12300, spent: 62300, limit: 50000 })
    expect(norm(text)).toBe('Te pasaste por $12.300')
  })
})

describe('budgetAlerts', () => {
  const budgets = [
    { category: 'Comida', status: 'warning', percentage: 85, spent: 42500, limit: 50000 },
    { category: 'Transporte', status: 'ok', percentage: 10, spent: 5000, limit: 50000 },
    { category: 'Delivery', status: 'over', percentage: 124.6, spent: 62300, limit: 50000 },
  ]
  it('lists over budgets first and skips ok ones', () => {
    const alerts = budgetAlerts(budgets)
    expect(alerts.map((a) => a.category)).toEqual(['Delivery', 'Comida'])
    expect(norm(alerts[0].text)).toBe('⚠ Te pasaste del presupuesto en Delivery ($62.300 de $50.000)')
    expect(alerts[1].text).toBe('Vas en 85% del presupuesto de Comida')
  })
  it('returns nothing without budgets', () => {
    expect(budgetAlerts(undefined)).toEqual([])
  })
})

describe('messages', () => {
  it('builds the category correction message with plurals', () => {
    expect(categoryUpdatedMessage({ merchant: 'RAPPI', category: 'Delivery', updated_count: 4 })).toBe(
      'Listo: 4 movimientos de RAPPI ahora son Delivery. Se aplicará también a tus próximas cartolas.',
    )
    expect(categoryUpdatedMessage({ merchant: 'RAPPI', category: 'Delivery', updated_count: 1 })).toContain(
      '1 movimiento de RAPPI ahora es Delivery',
    )
  })
  it('builds the forgotten rule message', () => {
    expect(ruleForgottenMessage('RAPPI', 3)).toBe('RAPPI volvió a clasificarse automáticamente (3 movimientos)')
  })
})

describe('periodLabels and month-aware sentences', () => {
  const change = { category: 'Delivery', current: 85000, previous: 60714, change_pct: 40 }
  it('uses relative wording for the latest month or all months', () => {
    expect(periodLabels({ month: '2026-11', previousMonth: '2026-10', latestMonth: '2026-11' })).toEqual(RELATIVE_LABELS)
    expect(periodLabels({})).toEqual(RELATIVE_LABELS)
  })
  it('names the real months when the selected one is not the latest', () => {
    const labels = periodLabels({ month: '2026-09', previousMonth: '2026-08', latestMonth: '2026-11' })
    expect(norm(changeSentence(change, labels))).toBe(
      'En septiembre 2026 gastaste $85.000 en Delivery, 40% más que agosto 2026.',
    )
    expect(norm(changeSentence({ ...change, current: 0, change_pct: -100 }, labels))).toBe(
      'En septiembre 2026 no gastaste en Delivery; en agosto 2026 gastaste $60.714.',
    )
    expect(norm(changeSentence({ ...change, previous: 0, change_pct: null }, labels))).toBe(
      'Gastaste $85.000 en Delivery; en agosto 2026 no tuviste gastos en esa categoría.',
    )
  })
})

describe('budget text with floor', () => {
  it('does not round up', () => {
    expect(norm(budgetStatusText({ status: 'warning', percentage: 79.6, remaining: 1, spent: 1, limit: 2 }))).toBe('79% · quedan $1')
    expect(norm(budgetStatusText({ status: 'warning', percentage: 99.6, remaining: 1, spent: 1, limit: 2 }))).toBe('99% · quedan $1')
  })
  it('alerts include the month', () => {
    const [alert] = budgetAlerts([{ category: 'Delivery', status: 'over', percentage: 124, spent: 37380, limit: 30000 }], '2026-11')
    expect(norm(alert.text)).toBe('⚠ En noviembre 2026 te pasaste del presupuesto en Delivery ($37.380 de $30.000)')
    const [warn] = budgetAlerts([{ category: 'Comida', status: 'warning', percentage: 85.9, spent: 1, limit: 2 }], '2026-11')
    expect(warn.text).toBe('Vas en 85% del presupuesto de Comida en noviembre 2026')
  })
})

describe('trimLeadingEmptyMonths', () => {
  const row = (month, total) => ({ month, total, by_category: {} })
  it('drops leading empties but keeps intermediate ones', () => {
    const series = [row('2026-06', 0), row('2026-07', 0), row('2026-08', 10), row('2026-09', 0), row('2026-10', 5)]
    expect(trimLeadingEmptyMonths(series).map((r) => r.month)).toEqual(['2026-08', '2026-09', '2026-10'])
  })
  it('keeps a single month and handles all-empty', () => {
    expect(trimLeadingEmptyMonths([row('2026-09', 0), row('2026-10', 7)])).toHaveLength(1)
    expect(trimLeadingEmptyMonths([row('2026-09', 0)])).toEqual([])
  })
})

describe('rules, categories and subscriptions helpers', () => {
  it('labels rule kinds and builds distinct keys', () => {
    expect(ruleKindLabel('expense')).toBe('gasto')
    expect(ruleKindLabel('income')).toBe('abono')
    expect(ruleKindLabel(undefined)).toBeNull()
    expect(ruleKey({ merchant: 'X', kind: 'income' })).not.toBe(ruleKey({ merchant: 'X', kind: 'expense' }))
  })
  it('rejects slashes in category names', () => {
    expect(categoryNameError('a/b')).toMatch(/\//)
    expect(categoryNameError('a\\b')).not.toBe('')
    expect(categoryNameError('Comida')).toBe('')
  })
  it('splits active and inactive subscriptions', () => {
    const list = [{ merchant: 'A', active: false }, { merchant: 'B', active: true }, { merchant: 'C' }]
    const { active, inactive } = splitSubscriptions(list)
    expect(active.map((s) => s.merchant)).toEqual(['B', 'C'])
    expect(inactive.map((s) => s.merchant)).toEqual(['A'])
  })
})
