import { useState } from 'react'
import { useNavigate } from 'react-router'
import { apiPost, setViewAs } from '../../shared/api'
import { useAuth } from '../../shared/auth'

// "View as customer": opens the ordering site as this customer sees it (their prices, their
// products), so staff can place an order for them. The server hands back a one-hour pass tied
// to this staff member; the banner at the top of the site has the Exit button.
export default function ViewAsButton({ cafe, compact = false }) {
  const { reload } = useAuth()
  const navigate = useNavigate()
  const [state, setState] = useState({ busy: false, error: '' })

  async function start() {
    setState({ busy: true, error: '' })
    try {
      const data = await apiPost(`accounts/customers/${cafe.id}/view-as`)
      setViewAs(data.token)
      await reload()
      navigate('/')
    } catch (error) {
      setViewAs(null)
      setState({ busy: false, error: error.message })
    }
  }

  const look = compact
    ? 'min-h-11 font-bold text-primary hover:underline'
    : 'min-h-11 rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40'
  return (
    <span className="inline-flex flex-col items-start">
      <button type="button" onClick={start} disabled={state.busy} className={`${look} whitespace-nowrap disabled:opacity-60`} aria-label={compact ? `View as ${cafe.business_name}` : undefined}>
        {state.busy ? 'Opening…' : 'View as customer'}
      </button>
      {state.error && <span role="alert" className="max-w-56 text-xs text-danger">{state.error}</span>}
    </span>
  )
}
