import { useCallback, useEffect, useState } from 'react'
import {
  deleteAllTransactions,
  getCategories,
  getSummary,
  getTransactions,
} from './api'
import CategoryPieChart from './components/CategoryPieChart'
import MonthSelector from './components/MonthSelector'
import SummaryCards from './components/SummaryCards'
import TransactionsTable from './components/TransactionsTable'
import UploadZone from './components/UploadZone'

export default function App() {
  const [month, setMonth] = useState('')
  const [category, setCategory] = useState('')
  const [summary, setSummary] = useState(null)
  const [transactions, setTransactions] = useState([])
  const [categories, setCategories] = useState([])
  const [error, setError] = useState('')
  // Se incrementa para forzar una recarga (tras subir o borrar datos).
  const [reloadKey, setReloadKey] = useState(0)
  // Clave de la última carga terminada; mientras difiera de la actual, se está cargando.
  const [loadedKey, setLoadedKey] = useState(null)

  const requestKey = `${month}|${category}|${reloadKey}`
  const loading = loadedKey !== requestKey

  // Las categorías se piden una sola vez al montar.
  useEffect(() => {
    const controller = new AbortController()
    getCategories(controller.signal)
      .then(setCategories)
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [])

  // Una sola fuente de carga: cada cambio de filtros o de reloadKey cancela la petición anterior.
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const key = `${month}|${category}|${reloadKey}`
    Promise.all([
      getSummary({ month }, signal),
      getTransactions({ month, category }, signal),
    ])
      .then(([summaryData, txData]) => {
        setSummary(summaryData)
        setTransactions(txData)
        setError('')
        setLoadedKey(key)
        // Si el mes elegido ya no existe, vuelve a "Todos los meses" sin pisar una selección más nueva.
        if (month && !summaryData.months_available.includes(month)) {
          setMonth((current) => (current === month ? '' : current))
        }
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message)
        setLoadedKey(key)
      })
    return () => controller.abort()
  }, [month, category, reloadKey])

  const reload = useCallback(() => setReloadKey((key) => key + 1), [])

  async function handleDeleteAll() {
    if (!window.confirm('¿Seguro que quieres borrar todos tus movimientos? Esta acción no se puede deshacer.')) {
      return
    }
    try {
      await deleteAllTransactions()
      setMonth('')
      setCategory('')
      reload()
    } catch (err) {
      setError(err.message)
    }
  }

  const hasData = summary && (summary.months_available.length > 0)

  return (
    <div className="app">
      <header className="header">
        <h1>Mis Gastos</h1>
        <p className="muted">Sube tu cartola y descubre en qué se te va la plata</p>
      </header>

      <main>
        <UploadZone onUploaded={reload} />

        {error && (
          <p className="message message--error" role="alert">
            {error}
          </p>
        )}

        {loading && !summary && <p className="muted loading">Cargando…</p>}

        {summary && !hasData && !error && (
          <section className="card empty">
            <h2>Aún no hay movimientos</h2>
            <p>
              Sube tu cartola bancaria (CSV o Excel) para ver tus gastos categorizados
              automáticamente.
            </p>
            <p className="muted">
              ¿Quieres probar primero? Hay un archivo de ejemplo en{' '}
              <code>data/cartola_ejemplo.csv</code>.
            </p>
          </section>
        )}

        {summary && hasData && (
          <>
            <div className="toolbar">
              <MonthSelector
                months={summary.months_available}
                value={month}
                onChange={setMonth}
              />
              {loading && <span className="muted" role="status">Actualizando…</span>}
            </div>
            <SummaryCards summary={summary} />
            <CategoryPieChart
              data={summary.by_category}
              selected={category}
              onSelect={setCategory}
            />
            <TransactionsTable
              transactions={transactions}
              categories={categories}
              category={category}
              onCategoryChange={setCategory}
              loading={loading}
            />
            <div className="danger-zone">
              <button type="button" className="link-danger" onClick={handleDeleteAll}>
                Borrar todos los datos
              </button>
            </div>
          </>
        )}
      </main>

      <footer className="footer">Tus datos se procesan localmente y no se comparten.</footer>
    </div>
  )
}
