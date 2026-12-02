const NETWORK_ERROR =
  'No se pudo conectar con el servidor. ¿Está corriendo el backend en el puerto 8000?'

// Cabecera exigida por el backend como protección CSRF en las llamadas que modifican datos.
const CSRF_HEADERS = { 'X-Requested-With': 'XMLHttpRequest' }

async function request(url, options = {}) {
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
