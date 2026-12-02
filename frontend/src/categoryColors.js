// Colores fijos por categoría, compartidos entre el gráfico y la tabla.
// Las claves deben coincidir con las de backend/app/rules.json (+ "Ingresos" y "Sin categoría").
// Cada color debe ser único y claramente distinguible de los demás (hay un test que lo verifica).
export const CATEGORY_COLORS = {
  Supermercado: '#2f9e44',
  Transporte: '#1c7ed6',
  Delivery: '#e8590c',
  Comida: '#f08c00',
  Suscripciones: '#9c36b5',
  'Servicios básicos': '#7048e8',
  Salud: '#0ca678',
  Entretención: '#e64980',
  Compras: '#a0522d',
  Transferencias: '#5c7080',
  Ingresos: '#0b7285',
  'Sin categoría': '#868e96',
}

// Para categorías no previstas; no repite colores de CATEGORY_COLORS.
const FALLBACK_PALETTE = [
  '#c92a2a', '#66a80f', '#a61e4d', '#364fc7', '#1864ab', '#5f3dc4',
]

// Para categorías no previstas: color estable derivado del nombre.
function hashColor(name) {
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return FALLBACK_PALETTE[hash % FALLBACK_PALETTE.length]
}

export function colorFor(category) {
  return CATEGORY_COLORS[category] ?? hashColor(category ?? 'Sin categoría')
}
