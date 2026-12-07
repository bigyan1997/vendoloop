import Field from '../../shared/components/Field'
import { SelectField } from '../../shared/components/ui'
import { STATES } from './helpers'

// The customer's details, shared by "Add a customer" and the customer page's edit form.
// Pass `activities` (the wholesaler's customer types) to show the reference code and type too.
export default function BusinessFields({ form, setForm, errors = {}, activities }) {
  const bind = (key) => ({
    value: form[key] ?? '',
    onChange: (e) => setForm({ ...form, [key]: e.target.value }),
    error: errors[key],
  })
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Business name" className="sm:col-span-2" maxLength={150} autoComplete="organization" {...bind('business_name')} />
      <Field label="ABN" hint="11 digits" inputMode="numeric" maxLength={20} {...bind('abn')} />
      <Field label="Phone" type="tel" autoComplete="tel" maxLength={20} {...bind('phone')} />
      <Field label="Street address" className="sm:col-span-2" autoComplete="street-address" maxLength={200} {...bind('street')} />
      <Field label="Suburb" autoComplete="address-level2" maxLength={100} {...bind('suburb')} />
      <div className="grid grid-cols-2 gap-4">
        <SelectField label="State" options={STATES} {...bind('state')} />
        <Field label="Postcode" inputMode="numeric" maxLength={4} autoComplete="postal-code" {...bind('postcode')} />
      </div>
      {activities && (
        <>
          <Field label="Reference code" hint="Optional. Your own account code, e.g. from your accounting system." maxLength={30} autoComplete="off" {...bind('reference_code')} />
          <SelectField
            label="Customer type"
            options={[{ value: '', label: 'None' }, ...activities.map((a) => ({ value: String(a.id), label: a.name }))]}
            {...bind('activity')}
          />
        </>
      )}
    </div>
  )
}
