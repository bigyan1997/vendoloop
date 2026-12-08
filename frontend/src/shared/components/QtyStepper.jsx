import { useState } from 'react'

export const MAX_QTY = 9999

// − [ 12 ] +  with 44px tap targets. Typing is allowed; the value is applied when it's a
// whole number from `min` to 9,999. onChange gets a number.
export default function QtyStepper({ value, onChange, label, min = 0, disabled = false }) {
  const [text, setText] = useState(String(value))
  const [shown, setShown] = useState(value)
  if (shown !== value) {
    // The value changed from outside (e.g. saved, or undone): show it.
    setShown(value)
    setText(String(value))
  }

  function apply(next) {
    const n = Math.max(min, Math.min(MAX_QTY, next))
    setText(String(n))
    if (n !== value) onChange(n)
  }

  function typed(raw) {
    const clean = raw.replace(/\D/g, '').slice(0, 4)
    setText(clean)
    if (clean !== '') apply(Number(clean))
  }

  const button =
    'flex size-11 shrink-0 items-center justify-center text-lg font-bold text-ink hover:bg-canvas disabled:cursor-not-allowed disabled:text-muted/50'
  return (
    <div role="group" aria-label={label} className="inline-flex items-center rounded-[10px] border border-line bg-white">
      <button type="button" className={`${button} rounded-l-[10px]`} onClick={() => apply(value - 1)} disabled={disabled || value <= min} aria-label={`One less ${label}`}>
        −
      </button>
      <input
        type="text"
        inputMode="numeric"
        aria-label={`Quantity of ${label}`}
        value={text}
        disabled={disabled}
        onChange={(e) => typed(e.target.value)}
        onBlur={() => text === '' && setText(String(value))}
        onFocus={(e) => e.target.select()}
        className="h-11 w-12 border-x border-line text-center text-[15px] font-bold tabular-nums text-ink outline-none focus:bg-tint disabled:bg-canvas"
      />
      <button type="button" className={`${button} rounded-r-[10px]`} onClick={() => apply(value + 1)} disabled={disabled || value >= MAX_QTY} aria-label={`One more ${label}`}>
        +
      </button>
    </div>
  )
}
