import { useId, useState } from 'react'
import { deleteBudget, setBudget } from '../api'
import { formatCLP, formatMonth, parseCLP } from '../format'
import { budgetStatusText } from '../insights'

const STATUS_LABEL = { ok: 'En orden', warning: 'Cerca del tope', over: 'Excedido' }

function BudgetRow({ budget, busy, onSave, onDelete }) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const percentage = Math.max(0, Math.min(100, Math.floor(budget.percentage)))
  const statusText = budgetStatusText(budget)
  const inputId = useId()

  function startEdit() {
    setValue(String(budget.limit))
    setError('')
    setEditing(true)
  }

  async function submit(event) {
    event.preventDefault()
    const limit = parseCLP(value)
    if (!limit) {
      setError('Ingresa un monto mayor a cero, por ejemplo 50.000.')
      return
    }
    const ok = await onSave(budget.category, limit)
    if (ok) setEditing(false)
  }

  return (
    <li className="budget">
      <div className="budget__head">
        <strong>{budget.category}</strong>
        <span className="muted">
          {formatCLP(budget.spent)} de {formatCLP(budget.limit)}
        </span>
      </div>
      <div
        className="progress"
        role="progressbar"
        aria-label={`Presupuesto de ${budget.category}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percentage}
        aria-valuetext={`${statusText}. ${STATUS_LABEL[budget.status] ?? ''}`}
      >
        <div className={`progress__bar progress__bar--${budget.status}`} style={{ width: `${percentage}%` }} />
      </div>
      <p className={`budget__status budget__status--${budget.status}`}>{statusText}</p>

      {editing ? (
        <form className="inline-form" onSubmit={submit}>
          <label className="visually-hidden" htmlFor={inputId}>
            Nuevo tope para {budget.category}
          </label>
          <input
            id={inputId}
            type="text"
            inputMode="numeric"
            value={value}
            disabled={busy}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && setEditing(false)}
          />
          <button type="submit" className="button button--small button--primary" disabled={busy}>
            Guardar
          </button>
          <button type="button" className="button button--small" disabled={busy} onClick={() => setEditing(false)}>
            Cancelar
          </button>
          {error && (
            <p className="field-error" role="alert">
              {error}
            </p>
          )}
        </form>
      ) : (
        <div className="budget__actions">
          <button
            type="button"
            className="button button--small"
            disabled={busy}
            aria-label={`Editar tope de ${budget.category}`}
            onClick={startEdit}
          >
            Editar
          </button>
          <button
            type="button"
            className="button button--small"
            disabled={busy}
            aria-label={`Eliminar presupuesto de ${budget.category}`}
            onClick={() => onDelete(budget.category)}
          >
            Eliminar
          </button>
        </div>
      )}
    </li>
  )
}

export default function BudgetsPanel({ budgets, categories, month, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [newCategory, setNewCategory] = useState('')
  const [newLimit, setNewLimit] = useState('')
  const formId = useId()

  if (!budgets) return null
  const list = budgets.budgets
  const monthLabel = budgets.month ?? month
  const used = new Set(list.map((b) => b.category))
  const available = categories.filter((c) => !used.has(c) && c !== 'Ingresos')

  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      await onChanged()
      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  function handleAdd(event) {
    event.preventDefault()
    const limit = parseCLP(newLimit)
    if (!newCategory) {
      setError('Elige una categoría para el presupuesto.')
      return
    }
    if (!limit) {
      setError('Ingresa un monto mayor a cero, por ejemplo 50.000.')
      return
    }
    run(() => setBudget(newCategory, limit, monthLabel)).then((ok) => {
      if (ok) {
        setNewCategory('')
        setNewLimit('')
      }
    })
  }

  function handleDelete(category) {
    if (!window.confirm(`¿Eliminar el presupuesto de ${category}?`)) return
    run(() => deleteBudget(category))
  }


  return (
    <section className="card" aria-label="Presupuestos">
      <h2>Presupuestos{monthLabel ? ` · ${formatMonth(monthLabel)}` : ''}</h2>
      {list.length === 0 ? (
        <p className="muted">Aún no defines presupuestos. Agrega uno para controlar tus gastos.</p>
      ) : (
        <ul className="budget-list">
          {list.map((b) => (
            <BudgetRow
              key={b.category}
              budget={b}
              busy={busy}
              onSave={(category, limit) => run(() => setBudget(category, limit, monthLabel))}
              onDelete={handleDelete}
            />
          ))}
        </ul>
      )}

      <form className="budget-form" onSubmit={handleAdd}>
        <h3>Agregar presupuesto</h3>
        <div className="budget-form__fields">
          <div className="field">
            <label htmlFor={`${formId}-category`}>Categoría</label>
            <select
              id={`${formId}-category`}
              value={newCategory}
              disabled={busy}
              onChange={(e) => setNewCategory(e.target.value)}
            >
              <option value="">Elegir…</option>
              {available.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${formId}-limit`}>Tope mensual (CLP)</label>
            <input
              id={`${formId}-limit`}
              type="text"
              inputMode="numeric"
              placeholder="50.000"
              value={newLimit}
              disabled={busy}
              onChange={(e) => setNewLimit(e.target.value)}
            />
          </div>
          <button type="submit" className="button button--primary" disabled={busy}>
            Agregar
          </button>
        </div>
      </form>
      {error && (
        <p className="message message--error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
