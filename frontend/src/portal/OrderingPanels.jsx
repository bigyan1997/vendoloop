import { Link } from 'react-router'
import { deadlineText, greeting, longDay, money, packText, plural } from '../shared/format'
import { useCart } from './cart'
import { lineKey, optionsText } from './ordering'
import { AddToCart, Thumb } from './ProductViews'

// The catalogue's panels: the welcome band, "Order again", and the order summary
// (a side panel on big screens, a bar at the bottom on phones).

export function WelcomeBand({ name, wholesaler, next, minimum, have }) {
  return (
    <section aria-label="Your next delivery" className="rounded-2xl bg-ink p-6 text-white sm:p-8">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-bold uppercase tracking-[0.15em] text-brand-on-dark">Ordering from {wholesaler}</p>
          <h1 className="mt-2 text-3xl leading-[1.05] tracking-[-0.035em] text-white sm:text-[40px]">
            {greeting()}, {name}
          </h1>
        </div>
        {next && (
          <div className="flex flex-col gap-3 rounded-xl bg-ink-2 p-4 sm:min-w-[360px]">
            <div className="flex items-start gap-3">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true" className="mt-0.5 flex-none text-sun">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
              <p className="text-[15px] leading-snug text-on-dark">
                Order by <strong className="text-white">{deadlineText(next.order_by)}</strong>
                <br />
                for delivery <strong className="text-white">{longDay(next.date)}</strong>
              </p>
            </div>
            {Number(next.ordered_total) > 0 && (
              <p className="text-sm text-on-dark">
                You already have{' '}
                <Link to="/orders" className="font-bold text-white underline underline-offset-2 hover:text-sun">
                  {money(next.ordered_total)} ordered
                </Link>{' '}
                for this day.
              </p>
            )}
            {minimum > 0 && <MinimumBar minimum={minimum} have={have} dark />}
          </div>
        )}
      </div>
    </section>
  )
}

export function MinimumBar({ minimum, have, dark = false }) {
  const share = Math.min(1, have / minimum)
  const reached = have >= minimum
  return (
    <div>
      <div className="flex flex-wrap justify-between gap-x-3 text-sm">
        <span className={dark ? 'text-on-dark' : 'text-muted'}>{reached ? 'Minimum reached' : `${money(minimum - have)} to go`}</span>
        <span className={`whitespace-nowrap font-bold tabular-nums ${dark ? 'text-white' : 'text-ink'}`}>
          {money(have)} of {money(minimum)} min.
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="Towards the minimum order"
        aria-valuemin={0}
        aria-valuemax={Number(minimum)}
        aria-valuenow={Math.min(have, minimum)}
        aria-valuetext={`${money(have)} of ${money(minimum)}`}
        className={`mt-1.5 h-2 overflow-hidden rounded-full ${dark ? 'bg-white/15' : 'bg-line'}`}
      >
        <div className={`h-full rounded-full ${reached ? 'bg-success' : dark ? 'bg-sun' : 'bg-primary'}`} style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  )
}

export function OrderAgain({ usuals, canOrder }) {
  const cart = useCart()
  if (!usuals.length) return null
  const notYet = usuals.filter((u) => cart.qty(lineKey(u.variant.id, u.options)) === 0)
  return (
    <section id="order-again" aria-labelledby="order-again-h" className="mt-8 scroll-mt-24">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="order-again-h" className="text-xl tracking-[-0.02em]">
            Order again
          </h2>
          <p className="text-sm text-muted">What you order most, with the amount you had last time.</p>
        </div>
        {canOrder && notYet.length > 1 && (
          <button
            type="button"
            onClick={() => notYet.forEach((u) => cart.setQty(lineKey(u.variant.id, u.options), u.quantity))}
            className="inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-4 text-sm font-bold text-ink hover:border-ink/40"
          >
            Add all {notYet.length} to cart
          </button>
        )}
      </div>
      <ul className="-mx-4 mt-3 flex snap-x gap-3 overflow-x-auto px-4 pb-2 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0">
        {usuals.map(({ variant, product, quantity, options }) => (
          <li key={lineKey(variant.id, options)} className="w-[232px] flex-none snap-start">
            <article className="flex h-full flex-col rounded-2xl border border-line bg-white p-4">
              <div className="flex gap-3">
                <Thumb product={product} className="size-12 rounded-lg text-sm" />
                <div className="min-w-0">
                  <h3 className="line-clamp-2 text-sm leading-snug">{product.name}</h3>
                  <p className="truncate text-xs text-muted">
                    {[...new Set([variant.name, packText(variant)]), optionsText(options)].filter(Boolean).join(' · ')}
                  </p>
                </div>
              </div>
              <p className="mt-3 flex items-baseline justify-between text-sm">
                <span className="text-muted">Last time {quantity}</span>
                <span className="font-extrabold tabular-nums text-ink">{money(variant.price)}</span>
              </p>
              {canOrder && (
                <div className="mt-3 flex justify-center">
                  <AddToCart variant={variant} product={product} chosen={options} qty={quantity} label={`Add ${quantity}`} />
                </div>
              )}
            </article>
          </li>
        ))}
      </ul>
    </section>
  )
}

// Big screens: always beside the products. Shows what's in the cart, an estimated subtotal
// and the minimum, then sends them to the cart to choose the day and place the order.
export function OrderPanel({ estimate, minimum, have, next }) {
  const cart = useCart()
  return (
    <aside aria-labelledby="your-order" className="sticky top-4 hidden max-h-[calc(100dvh-2rem)] flex-col rounded-2xl border border-line bg-white lg:flex">
      <div className="border-b border-line p-5">
        <h2 id="your-order" className="text-lg">
          Your order
        </h2>
        {next && <p className="text-sm text-muted">Next delivery {longDay(next.date)}</p>}
      </div>
      {estimate.lines.length === 0 ? (
        <p className="p-5 text-sm text-muted">Nothing here yet. Add products from the list and they’ll show here.</p>
      ) : (
        <ul className="min-h-0 flex-1 divide-y divide-line overflow-y-auto px-5">
          {estimate.lines.map((line) => (
            <li key={line.id} className="flex items-start justify-between gap-3 py-2.5 text-sm">
              <div className="min-w-0">
                <p className="truncate font-bold text-ink">{line.product.name}</p>
                <p className="truncate text-xs text-muted">
                  {[line.variant.name, optionsText(line.options)].filter(Boolean).join(', ')} × {line.qty}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1">
                <span className="tabular-nums text-ink">{money(line.total)}</span>
                <button
                  type="button"
                  onClick={() => cart.setQty(line.id, 0)}
                  aria-label={`Remove ${line.product.name} ${line.variant.name} ${optionsText(line.options)}`.trim()}
                  className="flex size-9 items-center justify-center rounded-lg text-muted hover:bg-canvas hover:text-danger"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" aria-hidden="true">
                    <path d="M6 6l12 12M18 6L6 18" />
                  </svg>
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-col gap-4 border-t border-line p-5">
        <div className="flex items-baseline justify-between">
          <span className="text-sm text-muted">Estimated subtotal, ex GST</span>
          <span className="text-lg font-extrabold tabular-nums text-ink">{money(estimate.subtotal)}</span>
        </div>
        {minimum > 0 && <MinimumBar minimum={minimum} have={have} />}
        <Link
          to="/cart"
          aria-disabled={cart.count === 0 || undefined}
          className={`inline-flex min-h-12 items-center justify-center rounded-[10px] px-5 font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${cart.count ? 'bg-primary text-white hover:bg-primary-hover' : 'pointer-events-none bg-canvas text-muted'}`}
        >
          Review order and choose day
        </Link>
      </div>
    </aside>
  )
}

// Phones and tablets: a bar at the bottom once something is in the cart.
export function CartBar({ estimate }) {
  const cart = useCart()
  if (!cart?.count) return null
  return (
    <div className="sticky bottom-4 z-20 mt-10 flex justify-center lg:hidden">
      <Link
        to="/cart"
        className="inline-flex min-h-12 items-center gap-3 rounded-full bg-ink px-6 font-bold text-white hover:bg-ink-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      >
        <span className="inline-flex min-w-7 items-center justify-center rounded-full bg-sun px-2 text-sm font-extrabold text-ink">{cart.count}</span>
        {plural('product', 'products')(cart.count)} · {money(estimate.subtotal)} · Review order
      </Link>
    </div>
  )
}
