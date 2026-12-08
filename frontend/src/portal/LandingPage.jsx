import { useEffect } from 'react'
import { Link, useLocation } from 'react-router'
import { accessFor, useAuth } from '../shared/auth'
import { cutoffText } from '../shared/format'
import { useTenant } from '../shared/tenant'
import ApplyForm from './ApplyForm'
import RichText from './RichText'
import SiteLayout from './SiteLayout'

// The front page of a wholesaler's site for anyone not signed in (and /welcome for everyone,
// so the wholesaler can look at it). The words come from Admin → Landing page; anything left
// blank falls back to plain text built from their name, or the section is left out.
// Everything is shown as plain text: nothing the wholesaler types is ever treated as HTML.
export default function LandingPage() {
  const { tenant } = useTenant()
  const { status, me } = useAuth()
  const signedIn = status === 'signedIn'
  const staff = signedIn && accessFor(me) === 'admin'
  const landing = tenant.landing || {}
  const areas = landing.delivery_areas || []
  const hasContact = Boolean(landing.phone || landing.email)
  const { hash } = useLocation()

  // Arriving from another page with #apply (e.g. "Apply" on the sign-in page): in-app
  // navigation doesn't jump to anchors by itself.
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])

  return (
    <SiteLayout>
      <Hero tenant={tenant} landing={landing} signedIn={signedIn} staff={staff} />
      {landing.cover_url && <Cover url={landing.cover_url} name={tenant.name} />}
      <HowItWorks />
      {landing.about?.content?.length > 0 && <About name={tenant.name} doc={landing.about} />}
      <section id="apply" aria-labelledby="apply-title" className="scroll-mt-6 border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[1fr_1.15fr] lg:gap-16 lg:py-24">
          <div className="flex flex-col gap-10">
            <div>
              <p className="eyebrow">Open a trade account</p>
              <h2 id="apply-title" className="mt-2 text-3xl sm:text-4xl">
                Apply to order from {tenant.name}
              </h2>
              <p className="mt-3 max-w-md text-[17px] leading-relaxed text-body">
                Tell us about your business. Once {tenant.name} approves your account, you can sign in, see your prices and place orders.
              </p>
            </div>
            {areas.length > 0 && <DeliveryAreas areas={areas} />}
            {hasContact && <Contact phone={landing.phone} email={landing.email} />}
          </div>
          <ApplyForm tenant={tenant} signedIn={signedIn} />
        </div>
      </section>
    </SiteLayout>
  )
}

function Hero({ tenant, landing, signedIn, staff }) {
  const headline = landing.headline || 'Wholesale ordering, made simple.'
  const intro =
    landing.intro ||
    `${tenant.name} supplies cafés, restaurants and food businesses. Open a trade account to see your prices and order online, any time before cutoff.`
  return (
    <section className="bg-ink text-white" aria-labelledby="hero-title">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-20 pt-12 sm:px-6 sm:pt-16 lg:grid-cols-[1.25fr_1fr] lg:gap-16 lg:pb-28 lg:pt-20">
        <div>
          <p className="text-[13px] font-bold uppercase tracking-[0.16em] text-flame">{landing.eyebrow || 'Wholesale supply'}</p>
          <h1 id="hero-title" className="mt-4 text-[40px] leading-[1.04] tracking-[-0.045em] text-white sm:text-6xl">
            <Highlighted text={headline} />
          </h1>
          <p className="mt-6 max-w-xl whitespace-pre-line text-lg leading-relaxed text-on-dark">{intro}</p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <a href="#apply" className="inline-flex min-h-[52px] items-center justify-center rounded-[10px] bg-primary px-6 text-base font-bold text-white hover:bg-primary-hover">
              Apply for a trade account
            </a>
            <Link
              to={staff ? '/preview' : signedIn ? '/' : '/login'}
              className="inline-flex min-h-[52px] items-center justify-center rounded-[10px] border border-white/30 px-6 text-base font-bold text-white hover:border-white/60 hover:bg-white/5"
            >
              {staff ? 'See products' : signedIn ? 'Go to ordering' : 'Customer login'}
            </Link>
          </div>
        </div>
        <OrderLoop cutoff={tenant.default_cutoff} />
      </div>
    </section>
  )
}

// Colours the headline's last word, the way the design system does on dark heroes.
function Highlighted({ text }) {
  const words = text.trim().split(/\s+/)
  if (words.length < 2) return <span className="text-brand-on-dark">{text}</span>
  const last = words.pop()
  const match = last.match(/^(.*?)([.!?,]*)$/)
  return (
    <>
      {words.join(' ')} <span className="text-brand-on-dark">{match[1]}</span>
      {match[2]}
    </>
  )
}

// The delivery loop: our motif. Only the cutoff has a real time (from the wholesaler's
// setting); the other steps say what happens without promising times we don't know.
function OrderLoop({ cutoff }) {
  const lock = cutoff ? cutoffText(cutoff.days_before, cutoff.time) : ''
  const steps = [
    { label: 'Any time', title: 'You order online', text: 'From your phone or computer, day or night. Your prices, your usual items.' },
    { label: lock ? `Cutoff · ${lock}` : 'Cutoff', title: 'Orders lock', text: 'Change or add to your order right up to the cutoff.' },
    { label: 'Next', title: 'Packed and on the way', text: 'Your order is picked, packed and loaded for your delivery day.' },
    { label: 'Delivery day', title: 'At your door', text: 'Delivered to your business, ready for service.' },
  ]
  return (
    <div className="rounded-2xl border border-white/10 bg-ink-2/60 p-6 sm:p-8">
      <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-on-dark">How an order travels</h2>
      <ol className="mt-6">
        {steps.map((step, i) => {
          const done = i < 2
          return (
            <li key={step.title} className="flex gap-4">
              <div className="flex flex-col items-center">
                <span
                  className={`flex size-10 shrink-0 items-center justify-center rounded-full border-[3px] text-sm font-extrabold ${
                    done ? 'border-sun bg-sun text-ink' : 'border-white/35 text-white'
                  }`}
                  aria-hidden="true"
                >
                  {i + 1}
                </span>
                {i < steps.length - 1 && <span aria-hidden="true" className="my-1 w-0 flex-1 border-l-[3px] border-dashed border-white/25" />}
              </div>
              <div className={i < steps.length - 1 ? 'pb-6' : ''}>
                <p className={`text-xs font-bold uppercase tracking-[0.12em] ${done ? 'text-sun' : 'text-on-dark'}`}>{step.label}</p>
                <p className="mt-1 text-lg font-extrabold tracking-[-0.02em] text-white">{step.title}</p>
                <p className="mt-0.5 text-[15px] leading-relaxed text-on-dark">{step.text}</p>
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

// The wholesaler's photo, overlapping the bottom of the dark hero.
function Cover({ url, name }) {
  return (
    <div className="relative">
      <div aria-hidden="true" className="absolute inset-x-0 top-0 h-1/2 bg-ink" />
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6">
        <img src={url} alt={`${name}`} className="aspect-[16/9] w-full rounded-2xl object-cover sm:aspect-[21/9]" />
      </div>
    </div>
  )
}

function HowItWorks() {
  const steps = [
    { title: 'Apply online', text: 'Send your business details below. It takes about two minutes.' },
    { title: 'Get approved', text: 'Once you’re approved, sign in to see the full range at your trade prices.' },
    { title: 'Order before cutoff', text: 'Place orders any time, and change them until they lock. No phone calls needed.' },
  ]
  return (
    <section id="how" aria-labelledby="how-title" className="scroll-mt-6">
      <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
        <p className="eyebrow">How it works</p>
        <h2 id="how-title" className="mt-2 text-3xl sm:text-4xl">
          From application to first delivery
        </h2>
        <ol className="mt-10 grid gap-5 md:grid-cols-3">
          {steps.map((step, i) => (
            <li key={step.title} className="rounded-2xl border border-line bg-white p-6 sm:p-7">
              <span aria-hidden="true" className="flex size-11 items-center justify-center rounded-xl bg-sun text-base font-extrabold text-ink">
                {i + 1}
              </span>
              <h3 className="mt-5 text-xl">{step.title}</h3>
              <p className="mt-2 text-[15px] leading-relaxed text-body">{step.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function About({ name, doc }) {
  return (
    <section aria-labelledby="about-title" className="border-t border-line bg-white">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-16 sm:px-6 lg:grid-cols-[1fr_2fr] lg:gap-16 lg:py-20">
        <div>
          <p className="eyebrow">About us</p>
          <h2 id="about-title" className="mt-2 text-3xl sm:text-4xl">
            {name}
          </h2>
        </div>
        <div className="max-w-2xl">
          <RichText doc={doc} />
        </div>
      </div>
    </section>
  )
}

function DeliveryAreas({ areas }) {
  return (
    <div id="areas" className="scroll-mt-6">
      <h3 className="text-xl">Where we deliver</h3>
      <dl className="mt-3 divide-y divide-line border-y border-line">
        {areas.map((row) => (
          <div key={`${row.area}-${row.days}`} className="flex flex-wrap justify-between gap-x-6 gap-y-1 py-3.5">
            <dt className="font-bold text-ink">{row.area}</dt>
            <dd className="text-body">{row.days}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function Contact({ phone, email }) {
  return (
    <div>
      <h3 className="text-xl">Questions?</h3>
      <ul className="mt-3 flex flex-col gap-1">
        {phone && (
          <li>
            <a href={`tel:${phone.replace(/[^\d+]/g, '')}`} className="inline-flex min-h-11 items-center font-bold text-primary hover:underline">
              {phone}
            </a>
          </li>
        )}
        {email && (
          <li>
            <a href={`mailto:${email}`} className="inline-flex min-h-11 items-center break-all font-bold text-primary hover:underline">
              {email}
            </a>
          </li>
        )}
      </ul>
    </div>
  )
}
