const NETWORK_ERROR =
  'No se pudo conectar con el servidor. ¿Está corriendo el backend en el puerto 8000?'

// Cabecera exigida por el backend como protección CSRF en las llamadas que modifican datos.
const CSRF_HEADERS = { 'X-Requested-With': 'XMLHttpRequest' }

async function request(url, options = {}, invalidMessage = 'Datos inválidos.') {
  let response
  try {
    response = await fetch(url, {
      ...options,
      headers: { ...CSRF_HEADERS, ...options.headers },
    })
  } catch (err) {
    // Una petición cancelada no es un error de red: se propaga para que el llamador la ignore.
    if (err.name === 'AbortError') throw err
    throw new Error(NETWORK_ERROR)
  }

  if (!response.ok) {
    let detail = `Error inesperado del servidor (${response.status}).`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
      // FastAPI devuelve una lista de errores de validación en los 422.
      else if (Array.isArray(body.detail)) detail = invalidMessage
    } catch {
      // la respuesta no era JSON; se usa el mensaje genérico
    }
    throw new Error(detail)
  }
  return response.json()
}

function withParams(path, params) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value) query.set(key, value)
  })
  const qs = query.toString()
  return qs ? `${path}?${qs}` : path
}

export function uploadFile(file) {
  const body = new FormData()
  body.append('file', file)
  return request('/api/upload', { method: 'POST', body })
}

export function getTransactions({ month, category } = {}, signal) {
  return request(withParams('/api/transactions', { month, category }), { signal })
}

export function getSummary({ month } = {}, signal) {
  return request(withParams('/api/summary', { month }), { signal })
}

export function getCategories(signal) {
  return request('/api/categories', { signal })
}

export function deleteAllTransactions() {
  return request('/api/transactions', { method: 'DELETE' })
}

export function updateTransactionCategory(id, category) {
  return request(`/api/transactions/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category }),
  }, 'Categoría inválida')
}

export function getMerchantRules(signal) {
  return request('/api/merchant-rules', { signal })
}

export function deleteMerchantRule(merchant, kind) {
  return request(withParams(`/api/merchant-rules/${encodeURIComponent(merchant)}`, { kind }), { method: 'DELETE' })
}

export function getMonthly({ months = 6, month } = {}, signal) {
  return request(withParams('/api/monthly', { months, month }), { signal })
}

export function getBudgets({ month } = {}, signal) {
  return request(withParams('/api/budgets', { month }), { signal })
}

export function setBudget(category, limit, month) {
  return request(withParams(`/api/budgets/${encodeURIComponent(category)}`, { month }), {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ limit }),
  }, 'Monto de presupuesto inválido')
}

export function deleteBudget(category) {
  return request(`/api/budgets/${encodeURIComponent(category)}`, { method: 'DELETE' })
}

export function getSubscriptions(signal) {
  return request('/api/subscriptions', { signal })
}
