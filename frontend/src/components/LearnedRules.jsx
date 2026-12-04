import { useState } from 'react'
import { deleteMerchantRule } from '../api'
import { colorFor } from '../categoryColors'
import { ruleForgottenMessage, ruleKey, ruleKindLabel } from '../insights'

export default function LearnedRules({ rules, onForgotten }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function forget(rule) {
    if (!window.confirm(`¿Olvidar la regla de ${rule.merchant}? Sus movimientos volverán a clasificarse automáticamente.`)) {
      return
    }
    setBusy(ruleKey(rule))
    setError('')
    try {
      const { reclassified } = await deleteMerchantRule(rule.merchant, rule.kind ?? 'expense')
      await onForgotten(ruleForgottenMessage(rule.merchant, reclassified))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <details className="card rules">
      <summary>Reglas aprendidas ({rules.length})</summary>
      {rules.length === 0 ? (
        <p className="muted">
          Aún no corriges ninguna categoría. Cuando lo hagas, la app lo recordará para tus próximas cartolas.
        </p>
      ) : (
        <ul className="rule-list">
          {rules.map((rule) => (
            <li key={ruleKey(rule)} className="rule-list__item">
              <span className="rule-list__merchant">{rule.merchant}</span>
              {ruleKindLabel(rule.kind) && <span className="tag">{ruleKindLabel(rule.kind)}</span>}
              <span aria-hidden="true">→</span>
              <span className="badge" style={{ '--badge-color': colorFor(rule.category) }}>
                {rule.category}
              </span>
              <span className="muted rule-list__count">
                {rule.transaction_count} {rule.transaction_count === 1 ? 'movimiento' : 'movimientos'}
              </span>
              <button
                type="button"
                className="button button--small"
                disabled={busy === ruleKey(rule)}
                aria-label={`Olvidar regla de ${rule.merchant}${ruleKindLabel(rule.kind) ? ` (${ruleKindLabel(rule.kind)})` : ''}`}
                onClick={() => forget(rule)}
              >
                Olvidar
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p className="message message--error" role="alert">
          {error}
        </p>
      )}
    </details>
  )
}
