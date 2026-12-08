import { useRef, useState } from 'react'
import { AFTER, BEFORE, SHOWCASE } from './content'
import { Eyebrow } from './SiteLayout'

// "Still taking orders by text at 10 pm?": how ordering works today, and with Vendoloop.
export function BeforeAfter() {
  return (
    <section className="bg-white px-5 py-20 sm:px-8 sm:py-[88px]">
      <div className="mx-auto max-w-[1240px]">
        <div className="flex max-w-[760px] flex-col gap-3">
          <Eyebrow>Sound familiar?</Eyebrow>
          <h2 className="text-[34px] leading-[1.05] tracking-[-0.04em] sm:text-[46px]">Still taking orders by text at 10 pm?</h2>
          <p className="text-[17px] leading-relaxed text-body">Running orders on phones, inboxes and memory works, until the day it doesn’t.</p>
        </div>
        <div className="mt-10 grid gap-5 md:grid-cols-2">
          <div className="rounded-2xl border border-line bg-canvas p-7">
            <h3 className="text-xl text-muted">Without Vendoloop</h3>
            <ul className="mt-5 flex flex-col gap-3.5">
              {BEFORE.map((item) => (
                <li key={item} className="flex gap-3 leading-relaxed text-body">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true" className="mt-0.5 flex-none text-muted">
                    <path d="M6 6l12 12M18 6L6 18" />
                  </svg>
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl border border-ink bg-ink p-7 text-white">
            <h3 className="text-xl text-white">
              With <span className="text-flame">Vendoloop</span>
            </h3>
            <ul className="mt-5 flex flex-col gap-3.5">
              {AFTER.map((item) => (
                <li key={item} className="flex gap-3 leading-relaxed text-on-dark">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" aria-hidden="true" className="mt-0.5 flex-none text-sun">
                    <path d="M5 12l5 5 9-10" />
                  </svg>
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}

// Feature tabs with real screenshots. Follows the ARIA tabs pattern: Left/Right/Home/End
// move between tabs, and only the chosen panel is shown.
export function Showcase() {
  const [active, setActive] = useState(SHOWCASE[0].id)
  const tabs = useRef({})
  const item = SHOWCASE.find((s) => s.id === active)

  function onKeyDown(event) {
    const i = SHOWCASE.findIndex((s) => s.id === active)
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: SHOWCASE.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    const id = SHOWCASE[(next + SHOWCASE.length) % SHOWCASE.length].id
    setActive(id)
    tabs.current[id]?.focus()
  }

  return (
    <section id="tour" className="scroll-mt-4 px-5 py-20 sm:px-8 sm:py-[88px]">
      <div className="mx-auto max-w-[1240px]">
        <div className="flex max-w-[760px] flex-col gap-3">
          <Eyebrow>See it working</Eyebrow>
          <h2 className="text-[34px] leading-[1.05] tracking-[-0.04em] sm:text-[46px]">One place for every order, price and customer.</h2>
        </div>

        {/* Scrolls sideways on a phone instead of wrapping. */}
        <div className="-mx-5 mt-8 overflow-x-auto px-5 sm:mx-0 sm:px-0">
          <div role="tablist" aria-label="Vendoloop features" className="flex w-max gap-2 rounded-xl border border-line bg-white p-1.5" onKeyDown={onKeyDown}>
            {SHOWCASE.map((s) => {
              const selected = s.id === active
              return (
                <button
                  key={s.id}
                  ref={(el) => {
                    tabs.current[s.id] = el
                  }}
                  type="button"
                  role="tab"
                  id={`tab-${s.id}`}
                  aria-selected={selected}
                  aria-controls={`panel-${s.id}`}
                  tabIndex={selected ? 0 : -1}
                  onClick={() => setActive(s.id)}
                  className={`min-h-11 whitespace-nowrap rounded-lg px-4 text-[15px] font-bold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${selected ? 'bg-ink text-white' : 'text-body hover:bg-canvas'}`}
                >
                  {s.tab}
                </button>
              )
            })}
          </div>
        </div>

        <div role="tabpanel" id={`panel-${item.id}`} aria-labelledby={`tab-${item.id}`} className="mt-8 grid items-center gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)]">
          <div className="flex flex-col gap-4">
            <h3 className="text-[28px] leading-[1.1] tracking-[-0.03em] sm:text-[32px]">{item.title}</h3>
            <p className="text-[17px] leading-relaxed text-body">{item.text}</p>
            <ul className="mt-1 flex flex-wrap gap-2">
              {item.points.map((p) => (
                <li key={p} className="rounded-full bg-tint px-3 py-1.5 text-sm font-bold text-primary">
                  {p}
                </li>
              ))}
            </ul>
          </div>
          <figure className="overflow-hidden rounded-2xl border border-line bg-white">
            <div className="flex gap-1.5 border-b border-line bg-[#ECEAE5] px-3.5 py-3" aria-hidden="true">
              <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
              <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
              <span className="size-2.5 rounded-full bg-[#D9D4CA]" />
            </div>
            <img key={item.id} src={item.image} alt={item.alt} width="1600" height="1000" className="block h-auto w-full" />
            <figcaption className="sr-only">Screenshot with example data</figcaption>
          </figure>
        </div>
        <p className="mt-4 text-right text-xs text-muted">Screenshots use a made-up wholesaler and customers.</p>
      </div>
    </section>
  )
}
