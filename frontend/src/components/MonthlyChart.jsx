import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { colorFor } from '../categoryColors'
import { formatCLP, formatMonth, formatMonthShort } from '../format'
import { trimLeadingEmptyMonths } from '../insights'
import MonthlyInsights from './MonthlyInsights'

const compact = new Intl.NumberFormat('es-CL', { notation: 'compact', maximumFractionDigits: 1 })

function StackTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const rows = payload.filter((item) => item.value > 0).reverse()
  const total = payload[0].payload.total
  return (
    <div className="tooltip">
      <strong>{formatMonthShort(label)}</strong>
      {rows.map((item) => (
        <span key={item.name}>
          <span className="dot" style={{ background: item.color }} /> {item.name}: {formatCLP(item.value)}
        </span>
      ))}
      <strong>Total: {formatCLP(total)}</strong>
    </div>
  )
}

export default function MonthlyChart({ monthly, monthsAvailable }) {
  if (!monthly) return null
  const { categories } = monthly
  // Los meses vacíos anteriores al primer gasto no aportan; los intermedios sí se muestran.
  const series = trimLeadingEmptyMonths(monthly.series)

  return (
    <section className="card" aria-label="Comparación por mes">
      <h2>Comparación por mes</h2>
      <MonthlyInsights monthly={monthly} monthsAvailable={monthsAvailable} />
      {series.length === 0 ? (
        <p className="muted">No hay gastos para comparar.</p>
      ) : (
        <>
          <div className="monthly-chart" role="img" aria-label="Gráfico de barras apiladas: gasto mensual por categoría">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series} barCategoryGap={series.length === 1 ? '35%' : '10%'} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--border)" />
                <XAxis dataKey="month" tickFormatter={formatMonthShort} stroke="var(--muted)" tick={{ fontSize: 12 }} />
                <YAxis tickFormatter={(v) => compact.format(v)} stroke="var(--muted)" tick={{ fontSize: 12 }} width={48} />
                <Tooltip content={<StackTooltip />} cursor={{ fill: 'var(--bg)' }} />
                {categories.map((cat) => (
                  <Bar
                    key={cat}
                    name={cat}
                    dataKey={(row) => row.by_category[cat] ?? 0}
                    stackId="gastos"
                    fill={colorFor(cat)}
                    isAnimationActive={false}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="visually-hidden">
            <caption>Gasto total por mes</caption>
            <thead>
              <tr>
                <th scope="col">Mes</th>
                <th scope="col">Total</th>
              </tr>
            </thead>
            <tbody>
              {series.map((row) => (
                <tr key={row.month}>
                  <th scope="row">{formatMonth(row.month)}</th>
                  <td>{formatCLP(row.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}
