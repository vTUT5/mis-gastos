import { changeSentence, periodLabels, selectChanges } from '../insights'

const NO_PREVIOUS = 'Aún no hay un mes anterior con datos para comparar.'

export default function MonthlyInsights({ monthly, monthsAvailable = [] }) {
  if (!monthly.previous_month || !monthly.changes || monthly.changes.length === 0) {
    return <p className="muted">{NO_PREVIOUS}</p>
  }
  const latestMonth = [...monthsAvailable].sort().at(-1)
  const labels = periodLabels({
    month: monthly.month,
    previousMonth: monthly.previous_month,
    latestMonth,
  })
  const changes = selectChanges(monthly.changes)
  if (changes.length === 0) {
    const text =
      labels.previous === 'el mes pasado'
        ? 'Tus gastos se mantuvieron parecidos al mes pasado.'
        : `Tus gastos de ${labels.current.replace(/^En /, '')} se mantuvieron parecidos a los de ${labels.previous}.`
    return <p className="muted">{text}</p>
  }
  return (
    <ul className="insights">
      {changes.map((change) => (
        <li key={change.category}>{changeSentence(change, labels)}</li>
      ))}
    </ul>
  )
}
