import { formatMonth } from '../format'

export default function MonthSelector({ months, value, onChange }) {
  return (
    <div className="field">
      <label htmlFor="month-select">Mes</label>
      <select id="month-select" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Todos los meses</option>
        {months.map((m) => (
          <option key={m} value={m}>
            {formatMonth(m)}
          </option>
        ))}
      </select>
    </div>
  )
}
