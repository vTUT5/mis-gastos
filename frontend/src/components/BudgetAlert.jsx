import { useState } from 'react'
import { budgetAlerts } from '../insights'

// La región aria-live está siempre presente y su contenido solo cambia cuando el texto de las
// alertas realmente cambia; así las recargas de datos no se re-anuncian en el lector de pantalla.
export default function BudgetAlert({ budgets, month }) {
  const alerts = budgetAlerts(budgets, month)
  const signature = alerts.map((alert) => `${alert.status}|${alert.text}`).join('\n')
  const [shown, setShown] = useState({ signature, alerts })
  if (shown.signature !== signature) setShown({ signature, alerts })

  return (
    <div className="budget-alerts" role="status" aria-live="polite">
      {shown.alerts.map((alert) => (
        <p
          key={alert.category}
          className={`message ${alert.status === 'over' ? 'message--error' : 'message--warning'}`}
        >
          {alert.text}
        </p>
      ))}
    </div>
  )
}
