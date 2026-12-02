import { formatCLP } from '../format'

export default function SummaryCards({ summary }) {
  const top = summary.by_category[0]
  const cards = [
    { label: 'Total gastado', value: formatCLP(summary.total_expenses), tone: 'expense' },
    { label: 'Total ingresos', value: formatCLP(summary.total_income), tone: 'income' },
    { label: 'Movimientos', value: summary.transaction_count.toLocaleString('es-CL') },
    { label: 'Categoría principal', value: top ? top.category : '—', hint: top ? formatCLP(top.total) : null },
  ]

  return (
    <section className="summary" aria-label="Resumen">
      {cards.map((card) => (
        <div className="card stat" key={card.label}>
          <span className="stat__label">{card.label}</span>
          <span className={`stat__value${card.tone ? ` stat__value--${card.tone}` : ''}`}>
            {card.value}
          </span>
          {card.hint && <span className="stat__hint">{card.hint}</span>}
        </div>
      ))}
    </section>
  )
}
