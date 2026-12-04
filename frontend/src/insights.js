import { formatCLP, formatMonth, formatPercent } from './format'

// Cambios menores a este monto no se muestran para no meter ruido.
export const MIN_RELEVANT_DIFF = 1000

export function selectChanges(changes, max = 3) {
  return (changes ?? []).filter((c) => Math.abs(c.diff) >= MIN_RELEVANT_DIFF).slice(0, max)
}

// Etiquetas temporales para las frases de comparación. Si el mes mostrado es el último con datos
// (o "Todos los meses") se habla de "este mes"; si no, se nombran los meses reales.
export const RELATIVE_LABELS = { current: 'Este mes', previous: 'el mes pasado', previousSubject: 'El mes pasado' }

export function periodLabels({ month, previousMonth, latestMonth } = {}) {
  if (!month || !previousMonth || !latestMonth || month === latestMonth) return RELATIVE_LABELS
  return {
    current: `En ${formatMonth(month)}`,
    previous: formatMonth(previousMonth),
    previousSubject: `En ${formatMonth(previousMonth)}`,
  }
}

// Frase en lenguaje natural para un cambio de gasto entre dos meses.
export function changeSentence(
  { category, current, previous, change_pct: changePct },
  labels = RELATIVE_LABELS,
) {
  const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1)
  if (current === 0) {
    return `${labels.current} no gastaste en ${category}; ${lower(labels.previousSubject)} gastaste ${formatCLP(previous)}.`
  }
  if (changePct === null || changePct === undefined || previous === 0) {
    return `Gastaste ${formatCLP(current)} en ${category}; ${lower(labels.previousSubject)} no tuviste gastos en esa categoría.`
  }
  const direction = changePct >= 0 ? 'más' : 'menos'
  return `${labels.current} gastaste ${formatCLP(current)} en ${category}, ${formatPercent(Math.abs(changePct))} ${direction} que ${labels.previous}.`
}

// ["Netflix", "Spotify", "Disney+", "HBO", "Prime"] -> "Netflix, Spotify, Disney+ y 2 más"
export function summarizeNames(names, shown = 3) {
  if (names.length <= shown) {
    if (names.length <= 1) return names.join('')
    return `${names.slice(0, -1).join(', ')} y ${names[names.length - 1]}`
  }
  return `${names.slice(0, shown).join(', ')} y ${names.length - shown} más`
}

// Texto de estado de un presupuesto, para no depender solo del color.
export function budgetStatusText({ status, percentage, remaining, spent, limit }) {
  if (status === 'over') return `Te pasaste por ${formatCLP(spent - limit)}`
  // floor: nunca mostrar 100% (ni 80%) si aún no se alcanza; el estado real lo da `status`.
  return `${Math.floor(percentage)}% · quedan ${formatCLP(remaining)}`
}

// Alertas de presupuestos en warning u over; las que se pasaron van primero.
export function budgetAlerts(budgets, month) {
  const period = month ? ` en ${formatMonth(month)}` : ''
  const items = (budgets ?? []).filter((b) => b.status === 'over' || b.status === 'warning')
  items.sort((a, b) => (a.status === b.status ? 0 : a.status === 'over' ? -1 : 1))
  return items.map((b) => ({
    category: b.category,
    status: b.status,
    text:
      b.status === 'over'
        ? `⚠ ${month ? `En ${formatMonth(month)} te` : 'Te'} pasaste del presupuesto en ${b.category} (${formatCLP(b.spent)} de ${formatCLP(b.limit)})`
        : `Vas en ${Math.floor(b.percentage)}% del presupuesto de ${b.category}${period}`,
  }))
}

function plural(n, one, many) {
  return n === 1 ? one : many
}

export function categoryUpdatedMessage({ merchant, category, updated_count: count }) {
  const verb = plural(count, 'ahora es', 'ahora son')
  return `Listo: ${count} ${plural(count, 'movimiento', 'movimientos')} de ${merchant} ${verb} ${category}. Se aplicará también a tus próximas cartolas.`
}

// Recorta los meses vacíos iniciales de la serie (los intermedios se conservan).
export function trimLeadingEmptyMonths(series) {
  const first = series.findIndex((row) => row.total > 0)
  return first === -1 ? [] : series.slice(first)
}

// Etiqueta del tipo de una regla aprendida; null si no hay que mostrarlo.
export function ruleKindLabel(kind) {
  if (kind === 'income') return 'abono'
  if (kind === 'expense') return 'gasto'
  return null
}

// Clave estable de una regla: el mismo comercio puede tener regla de gasto y de abono.
export function ruleKey(rule) {
  return `${rule.kind ?? 'expense'}:${rule.merchant}`
}

// Valida un nombre de categoría en el cliente; devuelve el mensaje de error o ''.
export function categoryNameError(name) {
  if (/[/\\]/.test(name)) return 'El nombre no puede contener "/" ni "\\".'
  return ''
}

// Separa suscripciones activas e inactivas (sin cobros recientes), activas primero.
export function splitSubscriptions(list) {
  const active = list.filter((s) => s.active !== false)
  const inactive = list.filter((s) => s.active === false)
  return { active, inactive }
}

export function ruleForgottenMessage(merchant, reclassified) {
  return `${merchant} volvió a clasificarse automáticamente (${reclassified} ${plural(reclassified, 'movimiento', 'movimientos')})`
}
