import { lazy, Suspense, useId } from 'react'

// The rich-text editor as a form field (label, hint, error), for product descriptions and
// "About you". The editor library is only downloaded when a screen with this field opens.
const RichEditor = lazy(() => import('./RichEditor'))

export default function RichTextField({ label, hint, error, className = '', ...editorProps }) {
  const id = useId()
  return (
    <div className={className}>
      <p id={`${id}-label`} className="mb-1.5 text-sm font-bold text-ink">
        {label}
      </p>
      <Suspense fallback={<div className="min-h-32 rounded-xl border border-line bg-white px-4 py-3 text-sm text-muted">Loading editor…</div>}>
        <RichEditor variant="simple" labelledBy={`${id}-label`} {...editorProps} />
      </Suspense>
      {hint && !error && <p className="mt-1.5 text-sm text-muted">{hint}</p>}
      {error && (
        <p className="mt-1.5 text-sm font-semibold text-danger" role="alert">
          {Array.isArray(error) ? error.join(' ') : error}
        </p>
      )}
    </div>
  )
}
