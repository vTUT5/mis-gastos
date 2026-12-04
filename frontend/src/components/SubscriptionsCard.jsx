import { formatCLP, formatDate } from '../format'
import { splitSubscriptions, summarizeNames } from '../insights'

function SubscriptionItem({ subscription: s, inactive }) {
  return (
    <li className={`subscription-list__item${inactive ? ' subscription-list__item--inactive' : ''}`}>
      <div>
        <strong>{s.merchant}</strong>
        {s.source.includes('pattern') && <span className="tag">recurrente</span>}
        {inactive && <span className="tag">Sin cobros recientes</span>}
        <div className="muted">
          {s.months_count} {s.months_count === 1 ? 'mes' : 'meses'} · último cobro {formatDate(s.last_charge)}
        </div>
      </div>
      <span className="subscription-list__amount">{formatCLP(s.monthly_amount)}</span>
    </li>
  )
}

export default function SubscriptionsCard({ subscriptions }) {
  if (!subscriptions) return null
  const { subscriptions: list, monthly_total: total } = subscriptions
  const { active, inactive } = splitSubscriptions(list)

  return (
    <section className="card" aria-label="Suscripciones">
      <h2>Suscripciones</h2>
      {list.length === 0 ? (
        <p className="muted">No detectamos cobros recurrentes todavía.</p>
      ) : (
        <>
          {active.length > 0 ? (
            <p className="subscriptions__summary">
              Pagas {summarizeNames(active.map((s) => s.merchant))}: <strong>{formatCLP(total)}</strong> al mes
            </p>
          ) : (
            <p className="subscriptions__summary">No tienes suscripciones activas.</p>
          )}
          {inactive.length > 0 && (
            <p className="muted">
              {inactive.length} {inactive.length === 1 ? 'posiblemente cancelada' : 'posiblemente canceladas'}
            </p>
          )}
          <details className="subscriptions__details">
            <summary>Ver detalle ({list.length})</summary>
            <ul className="subscription-list">
              {active.map((s) => (
                <SubscriptionItem key={s.merchant} subscription={s} inactive={false} />
              ))}
              {inactive.map((s) => (
                <SubscriptionItem key={s.merchant} subscription={s} inactive />
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  )
}
