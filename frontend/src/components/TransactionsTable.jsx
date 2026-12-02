import { useState } from 'react'
import { colorFor } from '../categoryColors'
import { formatCLP, formatDate } from '../format'

export default function TransactionsTable({
  transactions,
  categories,
  category,
  onCategoryChange,
  loading,
}) {
  const [search, setSearch] = useState('')

  const term = search.trim().toLowerCase()
  const visible = term
    ? transactions.filter(
        (t) =>
          t.merchant.toLowerCase().includes(term) ||
          t.description_raw.toLowerCase().includes(term),
      )
    : transactions

  const hasFilters = Boolean(category || term)

  function clearFilters() {
    setSearch('')
    onCategoryChange('')
  }

  return (
    <section className="card" aria-label="Movimientos" aria-busy={loading}>
      <h2>Movimientos</h2>
      <div className="filters">
        <div className="field">
          <label htmlFor="category-filter">Categoría</label>
          <select
            id="category-filter"
            value={category}
            onChange={(e) => onCategoryChange(e.target.value)}
          >
            <option value="">Todas las categorías</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--grow">
          <label htmlFor="search-input">Buscar</label>
          <input
            id="search-input"
            type="search"
            placeholder="Comercio o descripción"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {hasFilters && (
          <button type="button" className="button" onClick={clearFilters}>
            Limpiar filtros
          </button>
        )}
      </div>

      {visible.length === 0 ? (
        <p className="muted">No hay movimientos que coincidan con los filtros.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Fecha</th>
                <th scope="col">Comercio</th>
                <th scope="col">Categoría</th>
                <th scope="col" className="num">
                  Monto
                </th>
              </tr>
            </thead>
            <tbody>
              {visible.map((t) => {
                const isExpense = t.kind === 'expense'
                return (
                  <tr key={t.id}>
                    <td className="nowrap">{formatDate(t.date)}</td>
                    <td title={t.description_raw}>{t.merchant}</td>
                    <td>
                      <span
                        className="badge"
                        style={{ '--badge-color': colorFor(t.category) }}
                      >
                        {t.category}
                      </span>
                    </td>
                    <td className={`num nowrap ${isExpense ? 'amount--expense' : 'amount--income'}`}>
                      {isExpense ? '-' : '+'}
                      {formatCLP(t.amount)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted table-count">
        {visible.length} {visible.length === 1 ? 'movimiento' : 'movimientos'}
      </p>
    </section>
  )
}
