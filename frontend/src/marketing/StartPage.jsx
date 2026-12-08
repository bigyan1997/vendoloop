import { useCallback, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, apiPost } from '../shared/api'
import Alert from '../shared/components/Alert'
import Button from '../shared/components/Button'
import Field from '../shared/components/Field'
import Turnstile from '../shared/components/Turnstile'
import { CheckboxField, SelectField, TextAreaField } from '../shared/components/ui'
import SiteLayout, { Eyebrow } from './SiteLayout'
import usePageTitle from './usePageTitle'

// "Start free trial" / "Book a demo": a wholesaler asks to join (POST marketing/waitlist).
// Accounts are set up by the Vendoloop team for now (self-serve signup comes with Stripe
// billing in phase 3). The server checks everything again: bot check, rate limits, fields.

// Must match marketing/models.py.
const SELLS = [
  { value: '', label: 'Choose one' },
  { value: 'bakery', label: 'Bakery' },
  { value: 'coffee', label: 'Coffee' },
  { value: 'produce', label: 'Fruit and vegetables' },
  { value: 'meat_seafood', label: 'Meat and seafood' },
  { value: 'dairy', label: 'Dairy and chilled' },
  { value: 'beverages', label: 'Beverages' },
  { value: 'dry_goods', label: 'Dry goods and grocery' },
  { value: 'other', label: 'Something else' },
]
const CUSTOMERS = [
  { value: '', label: 'Choose one' },
  { value: 'under_30', label: 'Up to 30' },
  { value: '30_150', label: '30 to 150' },
  { value: 'over_150', label: 'More than 150' },
  { value: 'not_sure', label: 'Not sure' },
]
const PLANS = [
  { value: 'not_sure', label: 'Not sure yet' },
  { value: 'starter', label: 'Starter, $99 a month' },
  { value: 'growth', label: 'Growth, $249 a month' },
  { value: 'pro', label: 'Pro, $449 a month' },
]

export default function StartPage() {
  const [params] = useSearchParams()
  const demo = params.get('demo') === '1'
  usePageTitle(demo ? 'Book a demo' : 'Start your free trial')
  return (
    <SiteLayout>
      <section className="bg-ink px-5 pb-28 pt-14 text-white sm:px-8">
        <div className="mx-auto max-w-[1100px]">
          <Eyebrow onDark>{demo ? 'Book a demo' : '14-day free trial · no card needed'}</Eyebrow>
          <h1 className="mt-4 max-w-[760px] text-[38px] leading-[1.03] tracking-[-0.045em] text-white sm:text-[56px]">
            {demo ? (
              <>
                See it with <span className="text-flame">your</span> products.
              </>
            ) : (
              <>
                Start your <span className="text-flame">free</span> trial.
              </>
            )}
          </h1>
          <p className="mt-5 max-w-[620px] text-lg leading-relaxed text-on-dark">
            We’re opening Vendoloop to wholesalers in small groups, so we can set each one up properly. Tell us about your business and we’ll be in touch.
          </p>
        </div>
      </section>
      <div className="mx-auto -mt-16 grid max-w-[1100px] gap-8 px-5 pb-20 sm:px-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <WaitlistForm demo={demo} plan={params.get('plan')} />
        <NextSteps />
      </div>
    </SiteLayout>
  )
}

function NextSteps() {
  const steps = [
    ['We set up your account', 'Send us your product list and price lists as a spreadsheet, and we’ll import them with you.'],
    ['You invite your customers', 'They get their own login, their prices and your delivery days.'],
    ['Try it free for 14 days', 'You get all of Growth with no card needed. Pick a plan when you’re ready.'],
  ]
  return (
    <aside className="self-start rounded-2xl border border-line bg-white p-6 lg:mt-24" aria-labelledby="next-steps">
      <h2 id="next-steps" className="text-xl">
        What happens next
      </h2>
      <ol className="mt-4 flex flex-col gap-5">
        {steps.map(([title, text], i) => (
          <li key={title} className="flex gap-3.5">
            <span className="flex size-9 flex-none items-center justify-center rounded-full bg-ink text-sm font-extrabold text-sun">{i + 1}</span>
            <div>
              <h3 className="text-base tracking-normal">{title}</h3>
              <p className="mt-0.5 text-sm leading-relaxed text-body">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-6 border-t border-line pt-4 text-sm text-muted">
        Prices and limits are on the{' '}
        <Link to="/pricing" className="font-bold text-primary hover:underline">
          pricing page
        </Link>
        .
      </p>
    </aside>
  )
}

function WaitlistForm({ demo, plan }) {
  const [form, setForm] = useState(() => ({
    business_name: '',
    contact_name: '',
    email: '',
    phone: '',
    sells: '',
    customers: '',
    plan: PLANS.some((p) => p.value === plan) ? plan : 'not_sure',
    wants_demo: demo,
    message: '',
  }))
  const [website, setWebsite] = useState('') // bots fill this in; people never see it
  const [token, setToken] = useState(null)
  const [state, setState] = useState({ busy: false, error: null, fields: {}, done: false })
  const resetTurnstile = useRef(null)
  const onToken = useCallback((value) => setToken(value), [])

  if (state.done) {
    return (
      <div className="self-start rounded-2xl border border-line bg-white p-6 sm:p-10" role="status">
        <Eyebrow>Thank you</Eyebrow>
        <h2 className="mt-2 text-3xl">You’re on the list.</h2>
        <p className="mt-3 text-[17px] leading-relaxed text-body">
          We’ve emailed a copy to <span className="font-bold text-ink">{form.email}</span>, and we’ll be in touch soon to set up {form.business_name}
          {form.wants_demo ? ' and book your walkthrough' : ''}.
        </p>
        <p className="mt-3 text-sm text-muted">Nothing in your inbox after a few minutes? Check your spam folder.</p>
        <Link to="/" className="mt-6 inline-flex min-h-11 items-center font-bold text-primary hover:underline">
          ← Back to the homepage
        </Link>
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
    setState({ busy: true, error: null, fields: {}, done: false })
    try {
      await apiPost('marketing/waitlist', { ...form, website, turnstile_token: token })
      setState({ busy: false, error: null, fields: {}, done: true })
    } catch (error) {
      const fields = error instanceof ApiError ? error.fieldErrors() : {}
      const message = Object.keys(fields).length ? 'Please check the highlighted fields.' : error.message
      setState({ busy: false, error: message, fields, done: false })
      setToken(null) // each bot-check token works once
      resetTurnstile.current?.()
    }
  }

  return (
    <form onSubmit={submit} noValidate className="self-start rounded-2xl border border-line bg-white p-6 sm:p-8" aria-labelledby="start-form-title">
      <h2 id="start-form-title" className="text-2xl">
        About your business
      </h2>
      <p className="mt-1.5 text-[15px] text-muted">Takes a minute. Phone and message are optional.</p>

      {state.error && (
        <div className="mt-5">
          <Alert>{state.error}</Alert>
        </div>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <Field label="Business name" autoComplete="organization" maxLength={150} className="sm:col-span-2" {...bind('business_name')} />
        <Field label="Your name" autoComplete="name" maxLength={150} {...bind('contact_name')} />
        <Field label="Phone (optional)" type="tel" autoComplete="tel" maxLength={20} {...bind('phone')} />
        <Field label="Work email" type="email" autoComplete="email" inputMode="email" maxLength={254} className="sm:col-span-2" {...bind('email')} />
        <SelectField label="What do you sell?" options={SELLS} {...bind('sells')} />
        <SelectField label="How many business customers do you supply?" options={CUSTOMERS} {...bind('customers')} />
        <SelectField label="Plan you’re interested in" options={PLANS} className="sm:col-span-2" {...bind('plan')} />
        <TextAreaField
          label="Anything we should know? (optional)"
          maxLength={1000}
          className="sm:col-span-2"
          hint="For example how your customers order from you today, or the tools you use."
          {...bind('message')}
        />
        <CheckboxField
          label="I’d like a walkthrough"
          hint="A short video call where we show Vendoloop with your kind of products."
          className="sm:col-span-2"
          checked={form.wants_demo}
          onChange={(e) => setForm({ ...form, wants_demo: e.target.checked })}
        />
      </div>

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
      <Button type="submit" busy={state.busy} className="mt-4 min-h-[52px] w-full text-base">
        {form.wants_demo ? 'Send and book a walkthrough' : 'Send'}
      </Button>
      <p className="mt-4 text-center text-sm text-muted">
        We only use your details to contact you about Vendoloop. See our{' '}
        <Link to="/privacy" className="font-bold text-primary hover:underline">
          privacy notice
        </Link>
        .
      </p>
    </form>
  )
}
