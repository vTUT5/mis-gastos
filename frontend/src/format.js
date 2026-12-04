const clp = new Intl.NumberFormat('es-CL', {
  style: 'currency',
  currency: 'CLP',
  maximumFractionDigits: 0,
})

const MONTHS = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
]

export function formatCLP(n) {
  return clp.format(n ?? 0)
}

// "2026-11-03" -> "03-11-2026"
export function formatDate(iso) {
  const [year, month, day] = iso.split('-')
  return `${day}-${month}-${year}`
}

// "2026-11" -> "noviembre 2026"
export function formatMonth(ym) {
  const [year, month] = ym.split('-')
  return `${MONTHS[Number(month) - 1]} ${year}`
}

export function formatPercent(n) {
  return `${Number(n).toLocaleString('es-CL', { maximumFractionDigits: 1 })}%`
}

// "2026-11" -> "nov 2026"
export function formatMonthShort(ym) {
  const [year, month] = ym.split('-')
  return `${MONTHS[Number(month) - 1].slice(0, 3)} ${year}`
}

// "50.000" -> 50000, "$ 50000" -> 50000. Devuelve null si no es un monto entero válido.
export function parseCLP(text) {
  const clean = String(text ?? '').replace(/[$\s]/g, '')
  if (!/^(\d+|\d{1,3}(\.\d{3})+)$/.test(clean)) return null
  return Number(clean.replace(/\./g, ''))
}
