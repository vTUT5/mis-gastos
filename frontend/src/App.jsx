import { useEffect, useState } from 'react'
import { deleteAllTransactions } from './api'
import BudgetAlert from './components/BudgetAlert'
import BudgetsPanel from './components/BudgetsPanel'
import CategoryPieChart from './components/CategoryPieChart'
import LearnedRules from './components/LearnedRules'
import MonthSelector from './components/MonthSelector'
import MonthlyChart from './components/MonthlyChart'
import SubscriptionsCard from './components/SubscriptionsCard'
import SummaryCards from './components/SummaryCards'
import TransactionsTable from './components/TransactionsTable'
import UploadZone from './components/UploadZone'
import { useDashboardData } from './hooks/useDashboardData'
import { categoryUpdatedMessage } from './insights'

const NOTICE_DURATION_MS = 8000

export default function App() {
  const {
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
  } = useDashboardData()
  // Mensaje de confirmación (tipo toast) para correcciones de categoría y reglas.
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!notice) return undefined
    const timer = setTimeout(() => setNotice(''), NOTICE_DURATION_MS)
    return () => clearTimeout(timer)
  }, [notice])

  function announce(text) {
    setNotice(text)
    reload('transactions')
  }

  async function handleDeleteAll() {
    if (!window.confirm('¿Seguro que quieres borrar todos tus movimientos? Esta acción no se puede deshacer.')) {
      return
    }
    try {
      await deleteAllTransactions()
      setMonth('')
      setCategory('')
      setNotice('')
      reload('all')
    } catch (err) {
      setActionError(err.message)
    }
  }

  const hasData = summary && summary.months_available.length > 0

  return (
    <div className="app">
      <header className="header">
        <h1>Mis Gastos</h1>
        <p className="muted">Sube tu cartola y descubre en qué se te va la plata</p>
      </header>

      <main>
        <BudgetAlert budgets={budgets?.budgets} month={budgets?.month ?? month} />

        <UploadZone onUploaded={() => reload('all')} />

        {error && (
          <p className="message message--error" role="alert">
            {error}
          </p>
        )}

        <div aria-live="polite" role="status">
          {notice && <p className="message message--ok">{notice}</p>}
        </div>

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
            <div className="grid-2">
              <CategoryPieChart
                data={summary.by_category}
                selected={category}
                onSelect={setCategory}
              />
              <MonthlyChart monthly={monthly} monthsAvailable={summary.months_available} />
            </div>
            <div className="grid-2">
              <BudgetsPanel
                budgets={budgets}
                categories={categories}
                month={month}
                onChanged={() => reload('budgets')}
              />
              <SubscriptionsCard subscriptions={subscriptions} />
            </div>
            <TransactionsTable
              transactions={transactions}
              categories={categories}
              category={category}
              onCategoryChange={setCategory}
              onCategorySaved={(result) => announce(categoryUpdatedMessage(result))}
              loading={loading}
            />
            <LearnedRules rules={rules} onForgotten={announce} />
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
