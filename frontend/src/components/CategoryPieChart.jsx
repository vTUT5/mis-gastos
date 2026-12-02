import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { colorFor } from '../categoryColors'
import { formatCLP, formatPercent } from '../format'

function ChartTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const { category, total, percentage } = payload[0].payload
  return (
    <div className="tooltip">
      <strong>{category}</strong>
      <span>
        {formatCLP(total)} · {formatPercent(percentage)}
      </span>
    </div>
  )
}

export default function CategoryPieChart({ data, selected, onSelect }) {
  if (data.length === 0) {
    return (
      <section className="card chart">
        <h2>Gastos por categoría</h2>
        <p className="muted">No hay gastos en este período.</p>
      </section>
    )
  }

  function toggle(category) {
    onSelect(selected === category ? '' : category)
  }

  return (
    <section className="card chart" aria-label="Gastos por categoría">
      <h2>Gastos por categoría</h2>
      <div className="chart__body">
        <div className="chart__donut">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data}
                dataKey="total"
                nameKey="category"
                innerRadius="58%"
                outerRadius="90%"
                paddingAngle={2}
                onClick={(entry) => toggle(entry.category)}
                isAnimationActive={false}
              >
                {data.map((item) => (
                  <Cell
                    key={item.category}
                    fill={colorFor(item.category)}
                    fillOpacity={selected && selected !== item.category ? 0.35 : 1}
                    cursor="pointer"
                  />
                ))}
              </Pie>
              <Tooltip content={<ChartTooltip />} />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <ul className="legend">
          {data.map((item) => (
            <li key={item.category}>
              <button
                type="button"
                className={`legend__item${selected === item.category ? ' legend__item--active' : ''}`}
                aria-pressed={selected === item.category}
                onClick={() => toggle(item.category)}
              >
                <span className="dot" style={{ background: colorFor(item.category) }} />
                <span className="legend__name">{item.category}</span>
                <span className="legend__amount">{formatCLP(item.total)}</span>
                <span className="legend__pct">{formatPercent(item.percentage)}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <p className="muted chart__hint">Haz clic en una categoría para filtrar la tabla.</p>
    </section>
  )
}
