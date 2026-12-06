// Buttons from the design system. Primary uses the wholesaler's brand colour in their portal.
const VARIANTS = {
  primary: 'bg-primary text-white hover:bg-primary-hover disabled:opacity-60',
  dark: 'bg-ink text-white hover:bg-ink-2 disabled:opacity-60',
  outline: 'border border-line bg-white text-ink hover:border-ink/40 disabled:opacity-60',
  ghost: 'text-body hover:bg-ink/5',
}

export default function Button({ variant = 'primary', className = '', busy, children, ...props }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-bold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      disabled={busy || props.disabled}
      aria-busy={busy || undefined}
      {...props}
    >
      {busy && (
        <span
          aria-hidden="true"
          className="size-4 animate-spin rounded-full border-2 border-current border-r-transparent"
        />
      )}
      {children}
    </button>
  )
}
