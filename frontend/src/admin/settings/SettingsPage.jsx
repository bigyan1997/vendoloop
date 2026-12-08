import { useState } from 'react'
import { apiDelete, apiPatch, apiPost } from '../../shared/api'
import { isOwner, useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import ImageUpload from '../../shared/components/ImageUpload'
import { CheckboxField, Loading, PageHeader, Section, SelectField } from '../../shared/components/ui'
import { cutoffText, longDay, money, parsePrice, sydneyToday } from '../../shared/format'
import { brandOnDark, useTenant } from '../../shared/tenant'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'

const VENDOLOOP_ORANGE = '#C2410C'

export default function SettingsPage() {
  const { me } = useAuth()
  const owner = isOwner(me)
  const ordering = useApi('tenant-settings/ordering')
  const holidays = useApi('tenant-settings/holidays')
  const branding = useApi('tenant-settings/branding')
  const { tenant, update } = useTenant()

  return (
    <>
      <PageHeader eyebrow="Settings" title="Ordering & branding" intro="How ordering works for all your customers, and how your ordering site looks." />
      <div className="mt-8 flex flex-col gap-6">
        {!owner && <Alert tone="warning">Only the owner can change these settings. You can see them here.</Alert>}

        <Section
          title="Default order cutoff"
          intro="When orders lock for a delivery: quantities can’t change after this, and new products can’t be added. A category or a product can set its own cutoff instead."
        >
          {ordering.status === 'loading' && <Loading />}
          {ordering.status === 'error' && <ErrorAlert error={ordering.error} />}
          {ordering.status === 'ready' && <CutoffForm key={JSON.stringify(ordering.data)} settings={ordering.data} canEdit={owner} onSaved={ordering.setData} />}
        </Section>

        <Section
          title="Delivery days, minimum order and payment"
          intro="Which days you deliver, the smallest order you’ll deliver for one day, and your invoice terms. You can give a customer their own minimum or terms on their page."
        >
          {ordering.status === 'loading' && <Loading />}
          {ordering.status === 'error' && <ErrorAlert error={ordering.error} />}
          {ordering.status === 'ready' && <TermsForm key={JSON.stringify(ordering.data)} settings={ordering.data} canEdit={owner} onSaved={ordering.setData} />}
        </Section>

        <Section
          title="Holidays"
          intro="Days you don’t deliver, like Christmas Day. Customers can’t choose them, and regular orders that fall on one follow the rule under Delivery days."
        >
          {holidays.status === 'loading' && <Loading />}
          {holidays.status === 'error' && <ErrorAlert error={holidays.error} />}
          {holidays.status === 'ready' && <Holidays list={holidays.data} canEdit={owner} onChanged={holidays.reload} />}
        </Section>

        <Section title="Brand colour" intro="Replaces Vendoloop orange on buttons and links across your ordering site. Pick a colour dark enough for white text on it to be easy to read.">
          {branding.status === 'loading' && <Loading />}
          {branding.status === 'error' && <ErrorAlert error={branding.error} />}
          {branding.status === 'ready' && <BrandForm key={branding.data.brand_color} settings={branding.data} canEdit={owner} onSaved={branding.setData} />}
        </Section>

        <Section title="Logo" intro="Shown on your ordering site, landing page and in this admin. Without one, your initials are shown.">
          <ImageUpload
            path="tenant-settings/logo"
            url={tenant.logo_url}
            label="Your logo"
            maxMb={2}
            canEdit={owner}
            hint="JPG, PNG or WebP, up to 2 MB. A square logo on a transparent or white background works best."
            onChange={(data) => update({ logo_url: data.logo_url })}
          />
        </Section>
      </div>
    </>
  )
}

function CutoffForm({ settings, canEdit, onSaved }) {
  const [form, setForm] = useState({
    default_cutoff_days_before: String(settings.default_cutoff_days_before),
    default_cutoff_time: settings.default_cutoff_time.slice(0, 5),
  })
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const days = form.default_cutoff_days_before

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    try {
      onSaved(await apiPatch('tenant-settings/ordering', { ...form, default_cutoff_days_before: Number(days) }))
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <div className="grid gap-4 sm:max-w-md sm:grid-cols-2">
        <Field
          label="Days before delivery"
          hint="0 to 14. 0 = on the day."
          type="number"
          min={0}
          max={14}
          inputMode="numeric"
          disabled={!canEdit}
          value={days}
          onChange={(e) => setForm({ ...form, default_cutoff_days_before: e.target.value })}
          error={fields.default_cutoff_days_before}
        />
        <Field
          label="Time (Sydney)"
          type="time"
          disabled={!canEdit}
          value={form.default_cutoff_time}
          onChange={(e) => setForm({ ...form, default_cutoff_time: e.target.value })}
          error={fields.default_cutoff_time}
        />
      </div>
      {days !== '' && form.default_cutoff_time && (
        <p className="text-[15px] text-body">
          Orders lock <span className="font-bold text-ink">{cutoffText(Number(days), form.default_cutoff_time)}</span>, e.g. for a Friday delivery at{' '}
          <span className="font-bold text-ink">{lockExample(Number(days), form.default_cutoff_time)}</span>.
        </p>
      )}
      {canEdit && (
        <div className="flex justify-end">
          <Button type="submit" busy={state.busy}>
            Save cutoff
          </Button>
        </div>
      )}
    </form>
  )
}

// 0 = Monday, as the API stores them.
const DELIVERY_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

function TermsForm({ settings, canEdit, onSaved }) {
  const [days, setDays] = useState(settings.delivery_weekdays)
  const [minimum, setMinimum] = useState(Number(settings.minimum_order) > 0 ? settings.minimum_order : '')
  const [terms, setTerms] = useState(String(settings.payment_terms_days))
  const [email, setEmail] = useState(settings.orders_email)
  const [holidayRule, setHolidayRule] = useState(settings.holiday_rule)
  const [state, setState] = useState({ busy: false, error: null })
  const minimumValue = minimum.trim() === '' ? '0.00' : parsePrice(minimum)
  const termsValid = /^\d{1,2}$/.test(terms) && Number(terms) <= 90

  function toggle(day) {
    setDays((d) => (d.includes(day) ? d.filter((x) => x !== day) : [...d, day].sort()))
  }

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null })
    try {
      onSaved(
        await apiPatch('tenant-settings/ordering', {
          delivery_weekdays: days,
          minimum_order: minimumValue,
          payment_terms_days: Number(terms),
          orders_email: email.trim(),
          holiday_rule: holidayRule,
        }),
      )
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <fieldset>
        <legend className="text-sm font-bold text-ink">Delivery days</legend>
        <p className="mt-0.5 text-sm text-muted">Customers can only choose these days. Each product’s cutoff still applies.</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          {DELIVERY_DAYS.map((name, i) => (
            <CheckboxField key={name} label={name} checked={days.includes(i)} disabled={!canEdit} onChange={() => toggle(i)} />
          ))}
        </div>
        {(fields.delivery_weekdays || days.length === 0) && (
          <p className="mt-2 text-sm font-semibold text-danger">{fields.delivery_weekdays || 'Choose at least one day.'}</p>
        )}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Minimum order per delivery day (ex GST)"
          hint={minimumValue && Number(minimumValue) > 0 ? `A customer’s orders for one day must add up to ${money(minimumValue)}.` : 'Leave empty for no minimum.'}
          inputMode="decimal"
          placeholder="No minimum"
          disabled={!canEdit}
          value={minimum}
          onChange={(e) => setMinimum(e.target.value)}
          error={(minimum.trim() && !minimumValue && 'Enter an amount like 80 or 80.00.') || fields.minimum_order}
        />
        <Field
          label="Payment terms (days)"
          hint="Orders are on account: the invoice is due this many days later. 0 to 90."
          inputMode="numeric"
          disabled={!canEdit}
          value={terms}
          onChange={(e) => setTerms(e.target.value.trim())}
          error={(!termsValid && 'A whole number from 0 to 90.') || fields.payment_terms_days}
        />
        <Field
          label="Send new orders to (optional)"
          hint="Without one, new orders are emailed to the owner and staff."
          type="email"
          placeholder="orders@yourbusiness.com.au"
          disabled={!canEdit}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fields.orders_email}
          className="sm:col-span-2"
        />
        <SelectField
          label="When a regular order falls on a holiday"
          disabled={!canEdit}
          value={holidayRule}
          onChange={(e) => setHolidayRule(e.target.value)}
          options={HOLIDAY_RULES}
          error={fields.holiday_rule}
          className="sm:col-span-2"
        />
      </div>
      {canEdit && (
        <div className="flex justify-end">
          <Button type="submit" busy={state.busy} disabled={!days.length || (minimum.trim() && !minimumValue) || !termsValid}>
            Save
          </Button>
        </div>
      )}
    </form>
  )
}

const HOLIDAY_RULES = [
  { value: 'skip', label: 'Skip that delivery' },
  { value: 'next_day', label: 'Move it to the next delivery day' },
]

function Holidays({ list, canEdit, onChanged }) {
  const [date, setDate] = useState('')
  const [name, setName] = useState('')
  const [state, setState] = useState({ busy: false, error: null })
  const [today] = useState(sydneyToday)

  async function run(action) {
    setState({ busy: true, error: null })
    try {
      await action()
      setState({ busy: false, error: null })
      onChanged()
      return true
    } catch (error) {
      setState({ busy: false, error })
      return false
    }
  }

  async function add(event) {
    event.preventDefault()
    if (await run(() => apiPost('tenant-settings/holidays', { date, name: name.trim() }))) {
      setDate('')
      setName('')
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  const upcoming = list.filter((h) => h.date >= today)
  return (
    <div className="flex flex-col gap-5">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      {upcoming.length === 0 ? (
        <p className="text-sm text-muted">No holidays coming up.</p>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {upcoming.map((h) => (
            <li key={h.id} className="flex min-h-14 items-center justify-between gap-3 px-4 py-2">
              <span>
                <span className="font-bold text-ink">{longDay(h.date)}</span>
                {h.name && <span className="ml-2 text-muted">{h.name}</span>}
              </span>
              {canEdit && (
                <Button variant="outline" busy={state.busy} onClick={() => run(() => apiDelete(`tenant-settings/holidays/${h.id}`))}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canEdit && (
        <form onSubmit={add} noValidate className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <Field label="Date" type="date" min={today} value={date} onChange={(e) => setDate(e.target.value)} error={fields.date} />
          <Field label="Name (optional)" placeholder="Christmas Day" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} error={fields.name} className="sm:flex-1" />
          <Button type="submit" busy={state.busy} disabled={!date}>
            Add holiday
          </Button>
        </form>
      )}
    </div>
  )
}

function BrandForm({ settings, canEdit, onSaved }) {
  const [color, setColor] = useState(settings.brand_color || '')
  const [state, setState] = useState({ busy: false, error: null })
  const valid = color === '' || /^#[0-9a-fA-F]{6}$/.test(color)
  const preview = valid && color ? color : VENDOLOOP_ORANGE
  const lowContrast = contrastWithWhite(preview) < 4.5

  async function save(value) {
    setState({ busy: true, error: null })
    try {
      const saved = await apiPatch('tenant-settings/branding', { brand_color: value })
      applyBrand(saved.brand_color)
      onSaved(saved)
    } catch (error) {
      setState({ busy: false, error })
    }
  }

  const fields = state.error?.fieldErrors?.() || {}
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        save(color)
      }}
      noValidate
      className="flex flex-col gap-5"
    >
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end">
        <div>
          <label htmlFor="brand-picker" className="mb-1.5 block text-sm font-bold text-ink">
            Pick
          </label>
          <input
            id="brand-picker"
            type="color"
            disabled={!canEdit}
            value={preview}
            onChange={(e) => setColor(e.target.value.toUpperCase())}
            className="block h-11 w-16 cursor-pointer rounded-[10px] border border-line bg-white p-1 disabled:cursor-not-allowed"
          />
        </div>
        <Field
          label="Hex code"
          className="sm:w-48"
          placeholder={VENDOLOOP_ORANGE}
          maxLength={7}
          disabled={!canEdit}
          value={color}
          onChange={(e) => setColor(e.target.value.trim())}
          error={(!valid && 'Use the #RRGGBB format, e.g. #2F6B3A.') || fields.brand_color}
        />
      </div>

      {lowContrast && (
        <Alert tone="warning">
          White text on this colour is hard to read (contrast {contrastWithWhite(preview).toFixed(1)}:1, aim for 4.5:1 or more). Try a darker shade.
        </Alert>
      )}

      <div className="rounded-xl border border-line bg-canvas p-5">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-muted">Preview</p>
        <div className="mt-3 flex flex-wrap items-center gap-4">
          <span className="inline-flex min-h-11 items-center rounded-[10px] px-5 font-bold text-white" style={{ backgroundColor: preview }}>
            Add to order
          </span>
          <span className="font-bold underline" style={{ color: preview }}>
            View catalogue
          </span>
        </div>
      </div>

      {canEdit && (
        <div className="flex flex-wrap justify-end gap-2">
          {settings.brand_color && (
            <Button variant="outline" busy={state.busy} onClick={() => save('')}>
              Use Vendoloop orange
            </Button>
          )}
          <Button type="submit" busy={state.busy} disabled={!valid || color === (settings.brand_color || '')}>
            Save colour
          </Button>
        </div>
      )}
    </form>
  )
}

// Same rule as the page-load branding in shared/tenant.jsx: only a plain #RRGGBB is written.
function applyBrand(color) {
  const root = document.documentElement.style
  if (/^#[0-9a-fA-F]{6}$/.test(color || '')) {
    root.setProperty('--brand', color)
    root.setProperty('--brand-on-dark', brandOnDark(color))
  } else {
    root.removeProperty('--brand')
    root.removeProperty('--brand-on-dark')
  }
}

const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

// "2:00 pm on Thursday" for a Friday delivery.
function lockExample(days, time) {
  const day = WEEKDAYS[(((5 - days) % 7) + 7) % 7]
  const clock = cutoffText(0, time).replace('on the day at ', '')
  const weeks = days >= 7 ? ` ${Math.floor(days / 7) === 1 ? 'the week' : `${Math.floor(days / 7)} weeks`} before` : ''
  return days === 0 ? `${clock} on the Friday` : `${clock} on the ${day}${weeks}`
}

// WCAG contrast ratio of white text on a #RRGGBB background.
function contrastWithWhite(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
  return 1.05 / (luminance + 0.05)
}
