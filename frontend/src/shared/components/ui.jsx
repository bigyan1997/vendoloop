import { useEffect, useId, useRef, useState } from 'react'

// Small building blocks shared by the admin screens. Design system: charcoal + orange,
// white cards with a #E9E5DC border, 14–16px radius, no shadows or gradients.

export function PageHeader({ eyebrow, title, intro, actions }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="text-xs font-bold uppercase tracking-[0.14em] text-primary">{eyebrow}</p>
        )}
        <h1 className="mt-1 text-3xl sm:text-[34px]">{title}</h1>
        {intro && <p className="mt-1.5 max-w-2xl text-[15px] text-muted">{intro}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ className = '', children, ...props }) {
  return (
    <section className={`relative rounded-2xl border border-line bg-white ${className}`} {...props}>
      {children}
    </section>
  )
}

const BADGE_TONES = {
  neutral: 'bg-canvas text-body',
  brand: 'bg-tint text-primary',
  success: 'bg-success-bg text-success',
  warning: 'bg-warning-bg text-warning',
  dark: 'bg-ink text-white',
}

export function Badge({ tone = 'neutral', children }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-bold ${BADGE_TONES[tone]}`}
    >
      {children}
    </span>
  )
}

export function Loading({ children = 'Loading…' }) {
  return (
    <p className="flex items-center gap-2 py-10 text-muted" role="status">
      <span
        aria-hidden="true"
        className="size-4 animate-spin rounded-full border-2 border-muted/40 border-r-transparent"
      />
      {children}
    </p>
  )
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-line bg-white px-6 py-12 text-center">
      <LoopMark />
      <h2 className="mt-4 text-lg">{title}</h2>
      {children && <p className="mt-1 max-w-md text-[15px] text-muted">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

// The delivery-loop motif, drawn small for empty states.
function LoopMark() {
  return (
    <svg width="44" height="36" viewBox="0 0 76 64" aria-hidden="true">
      <path
        d="M24 51 L39.98 20.98 A17 17 0 1 1 45.63 48.76"
        fill="none"
        stroke="var(--color-line)"
        strokeWidth="8.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M9 11 L24 51" fill="none" stroke="var(--color-line)" strokeWidth="8.5" strokeLinecap="round" />
      <circle cx="45.63" cy="48.76" r="5.4" fill="var(--color-sun)" />
    </svg>
  )
}

const INPUT =
  'block min-h-11 w-full rounded-[10px] border bg-white px-3.5 text-[15px] text-ink outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20 disabled:bg-canvas disabled:text-muted'

// A labelled <select>. Pass options as [{value, label}].
export function SelectField({ label, hideLabel, options, error, className = '', ...props }) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className={hideLabel ? 'sr-only' : 'mb-1.5 block text-sm font-bold text-ink'}>
        {label}
      </label>
      <select id={id} className={`${INPUT} pr-9 ${error ? 'border-danger' : 'border-line'}`} {...props}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {error && <p className="mt-1.5 text-sm font-semibold text-danger">{error}</p>}
    </div>
  )
}

export function SearchInput({ label, className = '', ...props }) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <input id={id} type="search" placeholder={label} className={`${INPUT} border-line placeholder:text-muted/70`} {...props} />
    </div>
  )
}

// A modal using the native <dialog>: focus is trapped and Esc closes it, for free.
export function Dialog({ open, onClose, title, children, wide = false }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby={titleId}
      className={`m-auto w-[calc(100%-2rem)] ${wide ? 'max-w-2xl' : 'max-w-md'} rounded-2xl border border-line bg-white p-0 text-body backdrop:bg-ink/50`}
    >
      {open && (
        <div className="p-6">
          <h2 id={titleId} className="text-xl">
            {title}
          </h2>
          <div className="mt-4">{children}</div>
        </div>
      )}
    </dialog>
  )
}

// Tabs for switching a list view (e.g. Live / Archived). Real buttons with aria-pressed.
export function Toggle({ options, value, onChange, label }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-[10px] border border-line bg-white p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={`min-h-9 rounded-lg px-3.5 text-sm font-bold transition-colors ${value === o.value ? 'bg-ink text-white' : 'text-body hover:bg-ink/5'}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function TextAreaField({ label, hint, error, className = '', ...props }) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-bold text-ink">
        {label}
      </label>
      <textarea
        id={id}
        rows={3}
        aria-invalid={error ? true : undefined}
        className={`block w-full rounded-[10px] border bg-white px-3.5 py-2.5 text-[15px] text-ink outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 ${error ? 'border-danger' : 'border-line'}`}
        {...props}
      />
      {hint && !error && <p className="mt-1.5 text-sm text-muted">{hint}</p>}
      {error && <p className="mt-1.5 text-sm font-semibold text-danger">{error}</p>}
    </div>
  )
}

// A real checkbox with a big tap area and an optional explanation underneath.
export function CheckboxField({ label, hint, className = '', ...props }) {
  const id = useId()
  return (
    <div className={`flex gap-3 ${className}`}>
      <input id={id} type="checkbox" className="mt-0.5 size-5 shrink-0 cursor-pointer accent-[var(--color-primary)]" {...props} />
      <div>
        <label htmlFor={id} className="cursor-pointer text-[15px] font-bold text-ink">
          {label}
        </label>
        {hint && <p className="text-sm text-muted">{hint}</p>}
      </div>
    </div>
  )
}

// "Are you sure?" with the consequence spelled out. onConfirm may be async; errors show inline.
export function ConfirmDialog({ open, onClose, title, children, confirmLabel, onConfirm, tone = 'dark' }) {
  return (
    <Dialog open={open} onClose={onClose} title={title}>
      <ConfirmBody onClose={onClose} confirmLabel={confirmLabel} onConfirm={onConfirm} tone={tone}>
        {children}
      </ConfirmBody>
    </Dialog>
  )
}

function ConfirmBody({ onClose, confirmLabel, onConfirm, tone, children }) {
  const [state, setState] = useState({ busy: false, error: '' })
  async function confirm() {
    setState({ busy: true, error: '' })
    try {
      await onConfirm()
    } catch (error) {
      setState({ busy: false, error: error.message })
    }
  }
  return (
    <>
      <div className="text-[15px] text-body">{children}</div>
      {state.error && <p className="mt-4 rounded-xl bg-danger-bg px-4 py-3 text-sm font-semibold text-danger" role="alert">{state.error}</p>}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" onClick={onClose} className="min-h-11 rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40">
          Cancel
        </button>
        <button
          type="button"
          onClick={confirm}
          disabled={state.busy}
          className={`min-h-11 rounded-[10px] px-5 font-bold text-white disabled:opacity-60 ${tone === 'danger' ? 'bg-danger hover:bg-danger/90' : 'bg-ink hover:bg-ink-2'}`}
        >
          {state.busy ? 'Working…' : confirmLabel}
        </button>
      </div>
    </>
  )
}

// A titled white card section, used on detail and settings pages.
export function Section({ title, intro, actions, children, className = '' }) {
  return (
    <Card className={`p-6 ${className}`}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-xl">{title}</h2>
          {intro && <p className="mt-1 text-[15px] text-muted">{intro}</p>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-5">{children}</div>}
    </Card>
  )
}
