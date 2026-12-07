import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router'
import { STATES } from '../admin/cafes/helpers'
import { ApiError, apiPost } from '../shared/api'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import Turnstile from '../shared/components/Turnstile'
import { SelectField } from '../shared/components/ui'

const EMPTY = {
  business_name: '',
  abn: '',
  phone: '',
  street: '',
  suburb: '',
  state: 'NSW',
  postcode: '',
  contact_name: '',
  email: '',
  password: '',
}

// "Apply for a trade account": POST accounts/signup. The server checks everything again
// (bot check, rate limits, ABN, password strength). Next steps for the applicant: confirm
// their email, then wait for the wholesaler to approve them.
export default function ApplyForm({ tenant, signedIn }) {
  const [form, setForm] = useState(EMPTY)
  const [website, setWebsite] = useState('') // bots fill this in; people never see it
  const [token, setToken] = useState(null)
  const [state, setState] = useState({ busy: false, error: null, fields: {}, done: '' })
  const resetTurnstile = useRef(null)
  const onToken = useCallback((value) => setToken(value), [])

  if (signedIn) {
    return (
      <div className="self-start rounded-2xl border border-line bg-white p-6 sm:p-8">
        <h3 className="text-2xl">You’re signed in</h3>
        <p className="mt-2 text-[15px] leading-relaxed text-body">Applications are for new customers. Head to your ordering page instead.</p>
        <Link to="/" className="mt-6 inline-flex min-h-11 items-center rounded-[10px] bg-primary px-5 font-bold text-white hover:bg-primary-hover">
          Go to ordering
        </Link>
      </div>
    )
  }

  if (state.done) {
    return (
      <div className="self-start rounded-2xl border border-line bg-white p-6 sm:p-8" role="status">
        <h3 className="text-2xl">Check your email</h3>
        <p className="mt-2 text-[15px] leading-relaxed text-body">
          We’ve sent a link to <span className="font-bold text-ink">{form.email}</span>. Open it to confirm your email, and {tenant.name} will then review your application.
          We’ll email you when it’s approved.
        </p>
        <p className="mt-4 text-sm text-muted">Nothing there after a few minutes? Check your spam folder.</p>
      </div>
    )
  }

  const bind = (key) => ({
    value: form[key],
    onChange: (e) => setForm({ ...form, [key]: e.target.value }),
    error: state.fields[key],
  })

  async function submit(event) {
    event.preventDefault()
    if (!token) {
      setState({ ...state, error: 'Just a moment: we’re still checking you’re a person. Try again in a second.', fields: {} })
      return
    }
    setState({ busy: true, error: null, fields: {}, done: '' })
    try {
      const data = await apiPost('accounts/signup', { ...form, website, turnstile_token: token })
      setState({ busy: false, error: null, fields: {}, done: data.detail })
    } catch (error) {
      const fields = error instanceof ApiError ? error.fieldErrors() : {}
      const message = Object.keys(fields).length ? 'Please check the highlighted fields.' : error.message
      setState({ busy: false, error: message, fields, done: '' })
      setToken(null) // each bot-check token works once
      resetTurnstile.current?.()
    }
  }

  return (
    <form onSubmit={submit} noValidate className="self-start rounded-2xl border border-line bg-white p-6 sm:p-8" aria-labelledby="apply-form-title">
      <h3 id="apply-form-title" className="text-2xl">
        Apply for a trade account
      </h3>
      <p className="mt-1.5 text-[15px] text-muted">All fields are needed.</p>

      {state.error && (
        <div className="mt-5">
          <Alert>{state.error}</Alert>
        </div>
      )}

      <fieldset className="mt-6">
        <legend className="text-xs font-bold uppercase tracking-[0.14em] text-muted">Your business</legend>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <Field label="Business name" autoComplete="organization" maxLength={150} className="sm:col-span-2" {...bind('business_name')} />
          <Field label="ABN" inputMode="numeric" maxLength={20} hint="11 digits" {...bind('abn')} />
          <Field label="Business phone" type="tel" autoComplete="tel" maxLength={20} {...bind('phone')} />
          <Field label="Delivery address" autoComplete="street-address" maxLength={200} className="sm:col-span-2" {...bind('street')} />
          <Field label="Suburb" autoComplete="address-level2" maxLength={100} {...bind('suburb')} />
          <div className="grid grid-cols-2 gap-4">
            <SelectField label="State" options={STATES} {...bind('state')} />
            <Field label="Postcode" inputMode="numeric" autoComplete="postal-code" maxLength={4} {...bind('postcode')} />
          </div>
        </div>
      </fieldset>

      <fieldset className="mt-7">
        <legend className="text-xs font-bold uppercase tracking-[0.14em] text-muted">Your login</legend>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <Field label="Your name" autoComplete="name" maxLength={150} {...bind('contact_name')} />
          <Field label="Email" type="email" autoComplete="email" inputMode="email" maxLength={254} {...bind('email')} />
          <Field
            label="Choose a password"
            type="password"
            autoComplete="new-password"
            maxLength={256}
            className="sm:col-span-2"
            hint="At least 10 characters. A short sentence is easy to remember and hard to guess."
            {...bind('password')}
          />
        </div>
      </fieldset>

      {/* Hidden from people (and screen readers); only bots fill it in. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label>
          Website
          <input tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
        </label>
      </div>

      <div className="mt-6">
        <Turnstile onToken={onToken} resetRef={resetTurnstile} />
      </div>
      <Button type="submit" busy={state.busy} className="mt-4 w-full min-h-[52px] text-base">
        Send application
      </Button>
      <p className="mt-4 text-center text-sm text-muted">
        Already have an account?{' '}
        <Link to="/login" className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  )
}
