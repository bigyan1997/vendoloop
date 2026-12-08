import { AT_RISK, BUILT_FOR, FEATURES, INTEGRATIONS, PREVIEW_LINES, STEPS } from './content'
import { BeforeAfter, Showcase } from './Showcase'
import SiteLayout, { ButtonLink, Eyebrow, SoonTag } from './SiteLayout'
import usePageTitle from './usePageTitle'

// Vendoloop's homepage (root domain): dark hero with a product preview → "built for" strip →
// before and after → feature tabs with real screenshots → everything around the order →
// how it works → orange sales band → integrations → final call to action → footer.
export default function HomePage() {
  usePageTitle(null)
  return (
    <SiteLayout>
      <Hero />
      <BuiltFor />
      <BeforeAfter />
      <Showcase />
      <Features />
      <HowItWorks />
      <SalesBand />
      <Integrations />
      <FinalCta />
    </SiteLayout>
  )
}

function Hero() {
  return (
    <section className="overflow-hidden bg-ink px-5 pb-24 pt-14 text-white sm:px-8 sm:pt-[72px]">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-14">
        <div className="flex min-w-0 flex-[1_1_520px] flex-col gap-[22px]">
          <Eyebrow onDark>B2B ordering for food wholesalers</Eyebrow>
          <h1 className="text-[44px] leading-none tracking-[-0.045em] text-white sm:text-[68px]">
            Wholesale ordering, on a <span className="text-flame">loop</span>.
          </h1>
          <p className="max-w-[560px] text-lg leading-relaxed text-on-dark sm:text-[19px]">
            Cafés, restaurants, hotels, caterers: all your customers order from your own page, at their own prices, before your cutoffs. You get tomorrow’s orders in one list,
            not scattered across texts, emails and voicemail.
          </p>
          <div className="flex flex-wrap gap-3">
            <ButtonLink to="/start">Start 14-day free trial</ButtonLink>
            <ButtonLink to="/start?demo=1" variant="outlineDark">
              Book a demo
            </ButtonLink>
          </div>
          <p className="text-[13px] text-[#A3AAB6]">No card needed · Flat monthly price · Unlimited orders</p>
        </div>
        <ProductPreview />
      </div>
    </section>
  )
}

// An illustration of a customer's order screen, drawn in HTML (not a screenshot).
function ProductPreview() {
  return (
    <figure className="relative min-w-0 flex-[1_1_460px] pb-6" aria-label="Example: a customer’s Tuesday order in Vendoloop">
      <div className="overflow-hidden rounded-2xl border border-ink-2 bg-white text-ink">
        <div className="flex gap-1.5 bg-[#ECEAE5] px-3.5 py-3" aria-hidden="true">
          <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
          <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
          <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
        </div>
        <div className="flex flex-col gap-3 p-5 pb-24">
          <div className="flex items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold tracking-[0.14em] text-primary">STANDING ORDER</p>
              <p className="text-xl font-extrabold tracking-[-0.03em]">Tuesday delivery</p>
            </div>
            <span className="rounded-full bg-warning-bg px-2.5 py-1.5 text-xs font-bold text-warning">Cutoff in 3 h 12 m</span>
          </div>
          <ul className="flex flex-col gap-3">
            {PREVIEW_LINES.map((line) => (
              <li key={line.name} className="flex items-center justify-between gap-3 rounded-[10px] border border-line px-3 py-2.5">
                <div className="min-w-0">
                  <p className="text-sm font-bold">{line.name}</p>
                  <p className="text-xs text-muted">{line.meta}</p>
                </div>
                <span className={`text-sm font-extrabold ${line.locked ? 'text-[#A6380B]' : ''}`}>× {line.qty}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="absolute -bottom-2 left-3 flex w-[230px] flex-col gap-1 rounded-[14px] bg-sun px-4 py-3.5 text-ink sm:-left-7">
        <span className="text-[11px] font-extrabold tracking-[0.14em]">EMAILED ORDER READ</span>
        <span className="text-[15px] font-extrabold">6 of 7 lines matched</span>
        <span className="text-xs">tuesday_order.xlsx · ready to review</span>
      </div>
    </figure>
  )
}

function BuiltFor() {
  return (
    <section aria-label="Built for" className="border-b border-line bg-white px-5 py-[22px] sm:px-8">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-center gap-x-7 gap-y-3 font-bold text-body">
        <span className="text-xs tracking-[0.14em] text-muted">BUILT FOR</span>
        {BUILT_FOR.map((item, i) => (
          <span key={item} className="flex items-center gap-7">
            {i > 0 && (
              <span aria-hidden="true" className="hidden text-[#D9D4CA] lg:inline">
                /
              </span>
            )}
            {item}
          </span>
        ))}
      </div>
    </section>
  )
}

function Features() {
  return (
    <section id="features" className="mx-auto flex max-w-[1304px] scroll-mt-4 flex-col gap-10 px-5 pb-10 pt-20 sm:px-8 sm:pt-[88px]">
      <div className="flex max-w-[760px] flex-col gap-3">
        <Eyebrow>Everything around the order</Eyebrow>
        <h2 className="text-[34px] leading-[1.05] tracking-[-0.04em] sm:text-[46px]">Taking the order is the easy part. We handle what comes after it.</h2>
      </div>
      <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((f, i) => {
          const dark = i % 2 === 1
          return (
            <li key={f.title} className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-7">
              <div className="flex items-center justify-between gap-3">
                <span
                  aria-hidden="true"
                  className={`flex size-12 items-center justify-center rounded-xl text-[15px] font-extrabold ${dark ? 'bg-ink text-sun' : 'bg-tint text-primary'}`}
                >
                  {String(i + 1).padStart(2, '0')}
                </span>
                {f.soon && <SoonTag />}
              </div>
              <h3 className="text-[21px]">{f.title}</h3>
              <p className="leading-relaxed text-body">{f.text}</p>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

const STEP_TONES = {
  ink: 'bg-ink text-white',
  primary: 'bg-primary text-white',
  sun: 'bg-sun text-ink',
}

function HowItWorks() {
  return (
    <section id="how" className="mx-auto flex max-w-[1304px] scroll-mt-4 flex-col gap-9 px-5 pb-20 pt-14 sm:px-8 sm:pb-[88px]">
      <div className="flex flex-col gap-3">
        <Eyebrow>How it works</Eyebrow>
        <h2 className="text-[34px] tracking-[-0.04em] sm:text-[46px]">One loop, every day.</h2>
      </div>
      <ol className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4 lg:gap-0">
        {STEPS.map((s, i) => (
          <li key={s.title} className="flex flex-col gap-3.5 lg:pr-6">
            <div className="flex items-center">
              <span className={`flex size-[52px] flex-none items-center justify-center rounded-full font-extrabold ${STEP_TONES[s.tone]}`}>{i + 1}</span>
              <span aria-hidden="true" className="ml-3 flex-1 border-t-[3px] border-dashed border-[#D9D4CA]" />
            </div>
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-primary">{s.when}</p>
            <h3 className="text-xl tracking-[-0.02em]">{s.title}</h3>
            <p className="leading-relaxed text-body">{s.text}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

function SalesBand() {
  return (
    <section className="bg-primary px-5 py-[72px] text-white sm:px-8">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-12">
        <div className="flex min-w-0 flex-[1_1_460px] flex-col gap-4">
          <p className="flex flex-wrap items-center gap-3 text-xs font-bold tracking-[0.14em] text-[#FFE4CC]">
            FOR YOUR SALES TEAM
            <span className="rounded-full bg-ink px-2.5 py-0.5 text-xs tracking-normal text-sun">On the way</span>
          </p>
          <h2 className="text-[32px] leading-[1.05] tracking-[-0.04em] text-white sm:text-[44px]">Your reps know which customers are slipping before they leave.</h2>
          <p className="text-[17px] leading-relaxed text-[#FFE9D6]">
            Every night Vendoloop checks order history and flags accounts with falling volume, missed orders or overdue invoices. Reps get a planned
            day, a snapshot of each customer and somewhere quick to note every visit.
          </p>
        </div>
        <figure className="flex min-w-0 flex-[1_1_400px] flex-col gap-2.5 rounded-2xl bg-ink p-[22px]" aria-label="Example: the at-risk report">
          <p className="text-[11px] font-extrabold tracking-[0.14em] text-flame">AT-RISK THIS WEEK</p>
          <ul className="flex flex-col gap-2.5">
            {AT_RISK.map((r) => (
              <li key={r.cafe} className="flex justify-between gap-3 rounded-[10px] bg-ink-2 px-3.5 py-3">
                <span className="font-bold">{r.cafe}</span>
                <span className="text-right text-sm font-bold text-sun">{r.signal}</span>
              </li>
            ))}
          </ul>
        </figure>
      </div>
    </section>
  )
}

function Integrations() {
  return (
    <section id="integrations" className="mx-auto flex max-w-[1304px] scroll-mt-4 flex-wrap items-center gap-12 px-5 py-20 sm:px-8 sm:py-[88px]">
      <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-3">
        <Eyebrow>Integrations</Eyebrow>
        <h2 className="text-[32px] leading-[1.05] tracking-[-0.04em] sm:text-[42px]">Fits the tools you already run.</h2>
        <p className="leading-relaxed text-body">Invoices go to your accounts, routes go to your dispatch, and anything else can listen through webhooks.</p>
      </div>
      <ul className="grid min-w-0 flex-[1_1_560px] grid-cols-[repeat(auto-fit,minmax(170px,1fr))] gap-3.5">
        {INTEGRATIONS.map((item) => (
          <li key={item.name} className="flex flex-col gap-1.5 rounded-[14px] border border-line bg-white p-5">
            <span className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[17px] font-extrabold text-ink">{item.name}</span>
              {item.soon && <SoonTag />}
            </span>
            <span className="text-[13px] text-muted">{item.what}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function FinalCta() {
  return (
    <section className="bg-ink px-5 py-20 text-white sm:px-8 sm:py-[88px]">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-10">
        <div className="flex min-w-0 flex-[1_1_560px] flex-col gap-[18px]">
          <h2 className="text-[38px] leading-[1.02] tracking-[-0.045em] text-white sm:text-[54px]">
            Get off the phone. Get <span className="text-flame">on the loop</span>.
          </h2>
          <p className="max-w-[540px] text-lg leading-relaxed text-on-dark">
            From $99 a month. Set up in an afternoon: import your products and customers from a spreadsheet, invite your customers, done.
          </p>
          <div className="flex flex-wrap gap-3">
            <ButtonLink to="/start">Start free trial</ButtonLink>
            <ButtonLink to="/pricing" variant="outlineDark">
              See pricing
            </ButtonLink>
          </div>
        </div>
        <img src="/brand/svg/vendoloop-mark-outline-on-dark.svg" alt="" className="hidden w-[260px] flex-none md:block" />
      </div>
    </section>
  )
}
