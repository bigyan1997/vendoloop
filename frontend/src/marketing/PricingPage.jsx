import { ADD_ONS, COMPARE, FAQ, PLANS } from './content'
import SiteLayout, { ButtonLink, Eyebrow } from './SiteLayout'
import usePageTitle from './usePageTitle'

// Plans, prices and the full comparison. Prices must match docs/modules/marketing.md.
export default function PricingPage() {
  usePageTitle('Pricing')
  return (
    <SiteLayout>
      <section className="bg-ink px-5 pb-24 pt-14 text-white sm:px-8 sm:pt-[72px]">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-10">
          <div className="flex min-w-0 flex-[1_1_560px] flex-col gap-[18px]">
            <Eyebrow onDark>Pricing · flat monthly · unlimited orders</Eyebrow>
            <h1 className="max-w-[880px] text-[42px] leading-[1.02] tracking-[-0.04em] text-white sm:text-[64px]">
              One price. Every order. No <span className="text-flame">per-order</span> fees.
            </h1>
            <p className="max-w-[620px] text-lg leading-relaxed text-on-dark">
              Try Growth free for 14 days, no card needed. Prices in AUD a month, ex GST. Change or cancel any time.
            </p>
          </div>
          <img src="/brand/svg/vendoloop-mark-outline-on-dark.svg" alt="" className="hidden w-[280px] flex-none md:block" />
        </div>
      </section>

      <section aria-label="Plans" className="mx-auto -mt-14 max-w-[1264px] px-5 pb-14 sm:px-8">
        <ul className="grid items-stretch gap-5 md:grid-cols-3">
          {PLANS.map((plan) => (
            <PlanCard key={plan.id} plan={plan} />
          ))}
        </ul>
        <p className="mt-6 text-center text-sm text-muted">
          Add-ons on any plan: {ADD_ONS.join(' · ')}.
        </p>
      </section>

      <section className="bg-primary px-5 py-12 text-white sm:px-8">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-6">
          <div className="flex max-w-[720px] flex-col gap-2">
            <p className="text-[13px] font-bold uppercase tracking-[0.16em] text-[#FFE4CC]">On every plan</p>
            <p className="text-2xl font-extrabold leading-tight tracking-[-0.03em] sm:text-[32px]">
              Outgrow a limit? Nothing gets deleted. Your customers keep ordering while you upgrade.
            </p>
          </div>
          <ButtonLink to="/start?demo=1" variant="dark" size="md">
            Book a demo
          </ButtonLink>
        </div>
      </section>

      <Compare />
      <Faq />
    </SiteLayout>
  )
}

function PlanCard({ plan }) {
  const dark = plan.popular
  const to = `/start?plan=${plan.id}${plan.demo ? '&demo=1' : ''}`
  return (
    <li className={`flex flex-col gap-4 rounded-2xl border p-7 ${dark ? 'border-ink bg-ink text-white' : 'border-line bg-white text-ink'}`}>
      <div className="flex items-center justify-between gap-2">
        <h2 className={`text-[22px] ${dark ? 'text-white' : ''}`}>{plan.name}</h2>
        {plan.popular && <span className="rounded-full bg-sun px-2.5 py-1 text-xs font-extrabold text-ink">Most popular</span>}
      </div>
      <p className={`text-sm ${dark ? 'text-on-dark' : 'text-muted'}`}>{plan.for}</p>
      <p className="text-5xl font-extrabold tracking-[-0.04em]">
        ${plan.price}
        <span className="text-[15px] font-medium tracking-normal"> / month</span>
      </p>
      <ButtonLink to={to} variant={dark ? 'primary' : 'outline'} size="md" className="w-full">
        {plan.cta}
        <span className="sr-only"> on {plan.name}</span>
      </ButtonLink>
      <ul className="flex flex-col gap-2.5 text-sm">
        {plan.items.map((item) => (
          <li key={item} className="flex items-start gap-2.5">
            <Tick className={`mt-0.5 flex-none ${dark ? 'text-sun' : 'text-primary'}`} />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </li>
  )
}

function Tick({ className = '' }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" aria-hidden="true" className={className}>
      <path d="M5 12l5 5 9-10" />
    </svg>
  )
}

function Cell({ value }) {
  if (value === true) {
    return (
      <>
        <Tick className="inline text-primary" />
        <span className="sr-only">Included</span>
      </>
    )
  }
  if (value === false) {
    return (
      <>
        <span aria-hidden="true" className="text-muted">
          –
        </span>
        <span className="sr-only">Not included</span>
      </>
    )
  }
  return value
}

function Compare() {
  return (
    <section className="mx-auto max-w-[1264px] px-5 py-20 sm:px-8">
      <Eyebrow>Compare plans</Eyebrow>
      <h2 className="mt-3 text-[32px] tracking-[-0.04em] sm:text-[42px]">Everything in each plan.</h2>
      {/* Wide table: scrolls sideways inside its box on a phone. */}
      <div className="mt-8 overflow-x-auto rounded-2xl border border-line bg-white" tabIndex={0} aria-label="Plan comparison (scrolls sideways)">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="w-[34%] px-5 py-4 font-bold text-muted">
                <span className="sr-only">Feature</span>
              </th>
              {PLANS.map((p) => (
                <th key={p.id} scope="col" className="px-5 py-4 text-base font-extrabold text-ink">
                  {p.name}
                  <span className="block text-sm font-semibold text-muted">${p.price} / month</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {COMPARE.map((row) =>
              row.group ? (
                <tr key={row.group} className="bg-canvas">
                  <th scope="colgroup" colSpan={4} className="px-5 py-2.5 text-xs font-bold uppercase tracking-[0.14em] text-muted">
                    {row.group}
                  </th>
                </tr>
              ) : (
                <tr key={row.label} className="border-t border-line">
                  <th scope="row" className="px-5 py-3.5 font-semibold text-ink">
                    {row.label}
                  </th>
                  {row.values.map((v, i) => (
                    <td key={PLANS[i].id} className="px-5 py-3.5 text-body">
                      <Cell value={v} />
                    </td>
                  ))}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Faq() {
  return (
    <section className="border-t border-line bg-white px-5 py-20 sm:px-8">
      <div className="mx-auto max-w-[820px]">
        <Eyebrow>Questions</Eyebrow>
        <h2 className="mt-3 text-[32px] tracking-[-0.04em] sm:text-[42px]">Good to know.</h2>
        <div className="mt-8 divide-y divide-line border-y border-line">
          {FAQ.map((item) => (
            <details key={item.q} className="group py-1">
              <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 text-lg font-bold text-ink [&::-webkit-details-marker]:hidden">
                {item.q}
                <span aria-hidden="true" className="text-2xl font-normal text-primary transition-transform group-open:rotate-45">
                  +
                </span>
              </summary>
              <p className="pb-5 pr-10 leading-relaxed text-body">{item.a}</p>
            </details>
          ))}
        </div>
        <div className="mt-10 flex flex-wrap items-center gap-4">
          <ButtonLink to="/start" size="md">
            Start free trial
          </ButtonLink>
          <p className="text-muted">No card needed. We’ll set it up with you.</p>
        </div>
      </div>
    </section>
  )
}
