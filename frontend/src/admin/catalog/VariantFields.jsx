import { useId } from 'react'
import Field from '../../shared/components/Field'
import { CheckboxField, SelectField } from '../../shared/components/ui'
import CutoffFields from './CutoffFields'
import { UNITS } from './helpers'

// One size of a product. `value` is the form state from variantForm(); errors are per field.
export default function VariantFields({ value, onChange, errors = {}, fallbackText, showActive = false }) {
  const bind = (key) => ({ value: value[key], onChange: (e) => onChange({ ...value, [key]: e.target.value }), error: errors[key] })
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="SKU" hint="Your product code. Letters, numbers and . _ / -" maxLength={40} autoCapitalize="characters" {...bind('sku')} />
        <Field label="Size name" hint="e.g. 800g loaf, Case of 6" maxLength={100} {...bind('name')} />
        <SelectField label="Sold by" options={UNITS} {...bind('unit')} />
        <Field label="How many / how much" hint="e.g. 6 for a box of 6, 2.5 for 2.5 kg" inputMode="decimal" {...bind('pack_size')} />
        <Field label="Base price, ex GST ($)" hint="What customers pay unless a price list, group or own price applies." inputMode="decimal" {...bind('base_price')} />
        <GstChoice value={value.gst_applicable} onChange={(gst) => onChange({ ...value, gst_applicable: gst })} error={errors.gst_applicable} />
      </div>
      {showActive && (
        <CheckboxField
          label="Customers can order this size"
          hint="Turn off to hide it for now, e.g. out of stock for the season."
          checked={value.is_active}
          onChange={(e) => onChange({ ...value, is_active: e.target.checked })}
        />
      )}
      <CutoffFields value={value.cutoff} onChange={(cutoff) => onChange({ ...value, cutoff })} fallbackText={fallbackText} errors={errors} />
    </div>
  )
}

// GST has no default on purpose: fresh bread is GST-free, a croissant isn't, so you choose.
function GstChoice({ value, onChange, error }) {
  const options = [
    { v: true, label: 'GST applies (10%)' },
    { v: false, label: 'GST-free' },
  ]
  const name = useId()
  return (
    <fieldset>
      <legend className="mb-1.5 block text-sm font-bold text-ink">GST</legend>
      <div className="flex flex-col gap-1">
        {options.map((o) => (
          <label key={String(o.v)} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-[10px] border border-line px-3.5 has-[:checked]:border-primary has-[:checked]:bg-tint/40">
            <input type="radio" name={name} className="size-4 accent-[var(--color-primary)]" checked={value === o.v} onChange={() => onChange(o.v)} />
            <span className="text-[15px] text-ink">{o.label}</span>
          </label>
        ))}
      </div>
      {error && <p className="mt-1.5 text-sm font-semibold text-danger">{error}</p>}
    </fieldset>
  )
}
