import Field from '../../shared/components/Field'
import { CheckboxField } from '../../shared/components/ui'
import { cutoffText } from '../../shared/format'

// "Use its own cutoff" + days before + time. Off means it falls back (category, then default).
export default function CutoffFields({ value, onChange, fallbackText, errors = {} }) {
  return (
    <fieldset className="rounded-xl border border-line p-4">
      <legend className="px-1 text-sm font-bold text-ink">Order cutoff</legend>
      <CheckboxField
        label="Set its own cutoff"
        hint={value.own ? 'Orders for a delivery lock at this time.' : `Uses ${fallbackText}.`}
        checked={value.own}
        onChange={(e) => onChange({ ...value, own: e.target.checked })}
      />
      {value.own && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Field
              label="Days before delivery"
              type="number"
              min={0}
              max={14}
              inputMode="numeric"
              value={value.days}
              onChange={(e) => onChange({ ...value, days: e.target.value })}
              error={errors.cutoff_days_before}
            />
            <Field label="Time (Sydney)" type="time" value={value.time} onChange={(e) => onChange({ ...value, time: e.target.value })} error={errors.cutoff_time} />
          </div>
          {value.days !== '' && value.time && (
            <p className="mt-2 text-sm text-muted">Locks {cutoffText(Number(value.days), value.time)} each delivery.</p>
          )}
        </>
      )}
    </fieldset>
  )
}
