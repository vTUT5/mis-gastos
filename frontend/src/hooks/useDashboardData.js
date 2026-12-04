import { useCallback, useEffect, useState } from 'react'
import {
  getBudgets,
  getCategories,
  getMerchantRules,
  getMonthly,
  getSubscriptions,
  getSummary,
  getTransactions,
} from '../api'

// Qué cargas se repiten con cada grupo de `reload(group)` (según los datos que cambian de verdad):
//   'all'          -> todo. Subir cartola o borrar todos los datos cambian cualquier cosa.
//   'transactions' -> resumen+movimientos, mensual, presupuestos y meta (categorías, reglas,
//                     suscripciones). Corregir una categoría u olvidar una regla reclasifica
//                     movimientos: cambian los gastos por categoría y mes, lo gastado en cada
//                     presupuesto, las reglas aprendidas, las categorías existentes y las suscripciones.
//   'budgets'      -> solo presupuestos. Crear, editar o eliminar un tope no toca movimientos.
//   'meta'         -> solo categorías, reglas y suscripciones.
const RELOAD_GROUPS = {
  all: ['main', 'monthly', 'budgets', 'meta'],
  transactions: ['main', 'monthly', 'budgets', 'meta'],
  budgets: ['budgets'],
  meta: ['meta'],
}
const INITIAL_KEYS = { main: 0, monthly: 0, budgets: 0, meta: 0 }

// Centraliza las cargas del dashboard. Cada grupo de datos tiene su propio efecto con
// AbortController; cualquier cambio de filtros o de reloadKeys cancela las peticiones anteriores.
export function useDashboardData() {
  const [month, setMonth] = useState('')
  const [category, setCategory] = useState('')
  const [summary, setSummary] = useState(null)
  const [transactions, setTransactions] = useState([])
  const [monthly, setMonthly] = useState(null)
  const [budgets, setBudgets] = useState(null)
  const [categories, setCategories] = useState([])
  const [subscriptions, setSubscriptions] = useState(null)
  const [rules, setRules] = useState([])
  const [errors, setErrors] = useState({})
  // Contadores por grupo de datos; se incrementan para forzar su recarga (ver RELOAD_GROUPS).
  const [reloadKeys, setReloadKeys] = useState(INITIAL_KEYS)
  // Clave de la última carga principal terminada; mientras difiera de la actual, se está cargando.
  const [loadedKey, setLoadedKey] = useState(null)

  const requestKey = `${month}|${category}|${reloadKeys.main}`
  const loading = loadedKey !== requestKey

  const setSourceError = useCallback((source, message) => {
    setErrors((current) => ({ ...current, [source]: message }))
  }, [])

  // Resumen y movimientos (dependen de mes y categoría).
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const key = `${month}|${category}|${reloadKeys.main}`
    Promise.all([getSummary({ month }, signal), getTransactions({ month, category }, signal)])
      .then(([summaryData, txData]) => {
        setSummary(summaryData)
        setTransactions(txData)
        setSourceError('main', '')
        setLoadedKey(key)
        // Si el mes elegido ya no existe, vuelve a "Todos los meses" sin pisar una selección más nueva.
        if (month && !summaryData.months_available.includes(month)) {
          setMonth((current) => (current === month ? '' : current))
        }
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setSourceError('main', err.message)
        setLoadedKey(key)
      })
    return () => controller.abort()
  }, [month, category, reloadKeys.main, setSourceError])

  // Comparación mensual (depende del mes).
  useEffect(() => {
    const controller = new AbortController()
    getMonthly({ month }, controller.signal)
      .then((data) => {
        setMonthly(data)
        setSourceError('monthly', '')
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setSourceError('monthly', err.message)
      })
    return () => controller.abort()
  }, [month, reloadKeys.monthly, setSourceError])

  // Presupuestos (dependen del mes).
  useEffect(() => {
    const controller = new AbortController()
    getBudgets({ month }, controller.signal)
      .then((data) => {
        setBudgets(data)
        setSourceError('budgets', '')
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setSourceError('budgets', err.message)
      })
    return () => controller.abort()
  }, [month, reloadKeys.budgets, setSourceError])

  // Datos que no dependen de filtros: categorías, suscripciones y reglas aprendidas.
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([getCategories(signal), getSubscriptions(signal), getMerchantRules(signal)])
      .then(([categoriesData, subscriptionsData, rulesData]) => {
        setCategories(categoriesData)
        setSubscriptions(subscriptionsData)
        setRules(rulesData)
        // Si la categoría filtrada ya no existe, vuelve a "Todas" (sin pisar una selección válida).
        setCategory((current) => (current && !categoriesData.includes(current) ? '' : current))
        setSourceError('meta', '')
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setSourceError('meta', err.message)
      })
    return () => controller.abort()
  }, [reloadKeys.meta, setSourceError])

  const reload = useCallback(
    (group = 'all') => {
      const keys = RELOAD_GROUPS[group] ?? RELOAD_GROUPS.all
      setSourceError('action', '')
      setReloadKeys((current) => {
        const next = { ...current }
        keys.forEach((key) => {
          next[key] += 1
        })
        return next
      })
    },
    [setSourceError],
  )

  const setActionError = useCallback((message) => setSourceError('action', message), [setSourceError])

  const error = Object.values(errors).find(Boolean) ?? ''

  return {
    month,
    setMonth,
    category,
    setCategory,
    summary,
    transactions,
    monthly,
    budgets,
    categories,
    subscriptions,
    rules,
    error,
    setActionError,
    loading,
    reload,
  }
}
