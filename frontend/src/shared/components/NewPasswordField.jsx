import { useEffect, useState } from 'react'
import { includesPersonal, isLeaked, MIN_LENGTH, strength, STRENGTH_LABELS } from '../password'
import Field from './Field'

const BAR_COLOURS = ['bg-danger', 'bg-danger', 'bg-warning', 'bg-success', 'bg-success']
const LABEL_COLOURS = ['text-danger', 'text-danger', 'text-warning', 'text-success', 'text-success']

// A "choose a password" field with live ticks and a strength bar.
// `personal` is the person's name and email, when known, so we can warn about using them.
export default function NewPasswordField({ value, personal = [], label = 'Choose a password', ...fieldProps }) {
  const leak = useLeakCheck(value)
  const long = value.length >= MIN_LENGTH
  const checks = [
    { ok: long, text: `At least ${MIN_LENGTH} characters` },
    { ok: value !== '' && !/^\d+$/.test(value), bad: /^\d+$/.test(value) && long, text: 'Not only numbers' },
    personal.some(Boolean) && { ok: value !== '' && !includesPersonal(value, personal), bad: includesPersonal(value, personal), text: 'Not your name or email' },
    { ok: leak.state === 'clear', bad: leak.state === 'leaked', text: LEAK_TEXT[leak.state] },
  ].filter(Boolean)
  const score = strength(value, { personal, leaked: leak.state === 'leaked' })

  const after = (
    <div className="mt-2.5">
      <div className="flex items-center gap-3">
        <div className="grid flex-1 grid-cols-4 gap-1.5" aria-hidden="true">
          {[1, 2, 3, 4].map((n) => (
            <span key={n} className={`h-1.5 rounded-full ${value && score >= n ? BAR_COLOURS[score] : value && score === 0 && n === 1 ? 'bg-danger' : 'bg-line'}`} />
          ))}
        </div>
        <p className={`w-24 text-right text-sm font-bold ${value ? LABEL_COLOURS[score] : 'text-muted'}`} aria-live="polite">
          {value ? STRENGTH_LABELS[score] : ''}
          <span className="sr-only">{value ? ' password' : ''}</span>
        </p>
      </div>
      <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
        {checks.map((c) => (
          <li key={c.text} className={`flex items-center gap-2 ${c.ok ? 'text-success' : c.bad ? 'text-danger' : 'text-muted'}`}>
            <Mark ok={c.ok} bad={c.bad} />
            {c.text}
            <span className="sr-only">{c.ok ? ': done' : c.bad ? ': problem' : ': not yet'}</span>
          </li>
        ))}
      </ul>
      {value.length >= MIN_LENGTH && score < 3 && leak.state !== 'leaked' && (
        <p className="mt-2 text-sm text-muted">Make it stronger with a few more words. A short sentence is easy to remember and hard to guess.</p>
      )}
    </div>
  )

  return <Field label={label} type="password" autoComplete="new-password" maxLength={256} value={value} after={after} {...fieldProps} />
}

const LEAK_TEXT = {
  idle: 'Not in a data breach',
  checking: 'Checking data breaches…',
  clear: 'Not in a data breach',
  leaked: 'In a data breach: pick another',
  unknown: 'Couldn’t check breaches now',
}

// Checks the password against known breaches once typing pauses. Short passwords aren't
// sent at all (they fail anyway), which also keeps the number of checks down.
function useLeakCheck(password) {
  const [result, setResult] = useState({ password: '', state: 'idle' })
  const eligible = password.length >= MIN_LENGTH

  useEffect(() => {
    if (!eligible) return undefined
    let cancelled = false
    const timer = setTimeout(async () => {
      const leaked = await isLeaked(password)
      if (!cancelled) setResult({ password, state: leaked === null ? 'unknown' : leaked ? 'leaked' : 'clear' })
    }, 500)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [password, eligible])

  if (!eligible) return { state: 'idle' }
  return result.password === password ? result : { state: 'checking' }
}

function Mark({ ok, bad }) {
  if (bad) {
    return (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" aria-hidden="true" className="flex-none">
        <path d="M6 6l12 12M18 6L6 18" />
      </svg>
    )
  }
  if (ok) {
    return (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
        <path d="M5 12l5 5 9-10" />
      </svg>
    )
  }
  return <span aria-hidden="true" className="mx-[3px] size-2.5 flex-none rounded-full border-2 border-current" />
}
