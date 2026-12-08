const TONES = {
  danger: 'border-danger/25 bg-danger-bg text-danger',
  warning: 'border-warning/20 bg-warning-bg text-warning',
  success: 'border-success/20 bg-success-bg text-success',
  info: 'border-line bg-white text-body',
}

export default function Alert({ tone = 'danger', children }) {
  return (
    <div role={tone === 'danger' ? 'alert' : 'status'} className={`rounded-xl border px-4 py-3 text-sm font-semibold ${TONES[tone]}`}>
      {children}
    </div>
  )
}
