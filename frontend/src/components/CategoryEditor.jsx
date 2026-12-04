import { useState } from 'react'
import { updateTransactionCategory } from '../api'
import { colorFor } from '../categoryColors'
import { formatDate } from '../format'
import { categoryNameError } from '../insights'

const NEW_CATEGORY = '__new__'

// Celda de categoría editable: select con las categorías existentes y opción de crear una nueva.
export default function CategoryEditor({ transaction, categories, onSaved }) {
  const [creating, setCreating] = useState(false)
  const [newName, setNewName] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  // Valor optimista tras guardar: se muestra hasta que la recarga traiga el dato real.
  const [optimistic, setOptimistic] = useState(null)
  const current =
    optimistic && optimistic.from === transaction.category ? optimistic.to : transaction.category

  // Un gasto no puede pasar a "Ingresos"; se conserva solo si ya es la categoría actual.
  const selectable =
    transaction.kind === 'expense' ? categories.filter((c) => c !== 'Ingresos' || c === current) : categories
  const options = selectable.includes(current) ? selectable : [current, ...selectable]
  const label = `Categoría de ${transaction.merchant} del ${formatDate(transaction.date)}`

  async function save(category) {
    const name = category.trim()
    if (!name) return
    if (name === current) {
      setCreating(false)
      return
    }
    const invalid = categoryNameError(name)
    if (invalid) {
      setError(invalid)
      return
    }
    setSaving(true)
    setError('')
    try {
      const result = await updateTransactionCategory(transaction.id, name)
      setOptimistic({ from: transaction.category, to: name })
      setCreating(false)
      setNewName('')
      await onSaved(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  function handleSelect(event) {
    const { value } = event.target
    if (value === NEW_CATEGORY) {
      setCreating(true)
      return
    }
    save(value)
  }

  function cancelCreate() {
    setCreating(false)
    setNewName('')
    setError('')
  }

  // Al perder el foco con el campo vacío se cancela; con texto se conserva para no perder lo escrito.
  function handleBlur() {
    if (!saving && !newName.trim()) cancelCreate()
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter') {
      event.preventDefault()
      save(newName)
    } else if (event.key === 'Escape') {
      cancelCreate()
    }
  }

  return (
    <div className="category-editor">
      {creating ? (
        <div className="category-editor__new">
          <input
            type="text"
            aria-label={`Nueva categoría para ${transaction.merchant} del ${formatDate(transaction.date)}`}
            autoFocus
            maxLength={40}
            placeholder="Nombre de la categoría"
            value={newName}
            disabled={saving}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={handleKeyDown}
            onBlur={handleBlur}
          />
          <button
            type="button"
            className="button button--small button--primary"
            disabled={saving || !newName.trim()}
            onClick={() => save(newName)}
          >
            Guardar
          </button>
          <button type="button" className="button button--small" disabled={saving} onClick={cancelCreate}>
            Cancelar
          </button>
        </div>
      ) : (
        <div className="category-editor__select">
          <select
            aria-label={label}
            className="category-select"
            style={{ '--badge-color': colorFor(current) }}
            value={current}
            disabled={saving}
            aria-busy={saving}
            onChange={handleSelect}
          >
            {options.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
            <option value={NEW_CATEGORY}>Nueva categoría…</option>
          </select>
          {transaction.category_source === 'user' && (
            <span className="user-mark" title="Categoría corregida por ti">
              <span aria-hidden="true">✎ tú</span>
              <span className="visually-hidden">Categoría corregida por ti</span>
            </span>
          )}
        </div>
      )}
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
