import { useId, useState } from 'react'
import Button from '../shared/components/Button'
import QtyStepper from '../shared/components/QtyStepper'
import { Dialog } from '../shared/components/ui'
import { cutoffText, money, packText } from '../shared/format'
import { useCart } from './cart'
import { initials, lineKey, missingOption, optionsText } from './ordering'
import RichText from './RichText'

// The two ways to see products: a quick-order list (one row per size, quantity right there)
// and cards with photos for browsing.

export function ListView({ categories, canOrder, notice }) {
  return categories.map((category) => (
    <section key={category.id} id={`category-${category.id}`} className="mt-8 scroll-mt-24 first:mt-6" aria-labelledby={`h-${category.id}`}>
      <CategoryHeading category={category} />
      <ul className="mt-3 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white">
        {category.products.map((product) => (
          <ListProduct key={product.id} product={product} canOrder={canOrder} notice={notice} />
        ))}
      </ul>
    </section>
  ))
}

export function CardsView({ categories, canOrder, notice }) {
  return categories.map((category) => (
    <section key={category.id} id={`category-${category.id}`} className="mt-8 scroll-mt-24 first:mt-6" aria-labelledby={`h-${category.id}`}>
      <CategoryHeading category={category} />
      <ul className="mt-3 grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">
        {category.products.map((product) => (
          <CardProduct key={product.id} product={product} canOrder={canOrder} notice={notice} />
        ))}
      </ul>
    </section>
  ))
}

function ListProduct({ product, canOrder, notice }) {
  const [chosen, setChosen] = useState({})
  return (
    <li className="p-4 sm:px-5">
      <div className="flex gap-3.5">
        <Thumb product={product} className="size-14 rounded-xl text-base" />
        <div className="min-w-0 flex-1">
          <ProductTitle product={product} />
          {canOrder && <OptionPicker product={product} chosen={chosen} onChange={setChosen} />}
          <ul className="mt-1.5 flex flex-col">
            {product.variants.map((variant) => (
              <li key={variant.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-dashed border-line py-2.5 first:border-t-0 first:pt-1">
                <VariantInfo variant={variant} notice={notice} />
                <div className="flex items-center gap-4">
                  <Price variant={variant} />
                  {canOrder && <AddToCart variant={variant} product={product} chosen={chosen} />}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </li>
  )
}

function CardProduct({ product, canOrder, notice }) {
  const [chosen, setChosen] = useState({})
  return (
    <li>
      <article className="flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-white">
        <Thumb product={product} className="aspect-[16/10] w-full text-3xl" placeholderClassName="h-24 w-full text-2xl" />
        <div className="flex flex-1 flex-col p-5">
          <ProductTitle product={product} />
          {canOrder && <OptionPicker product={product} chosen={chosen} onChange={setChosen} />}
          <ul className="mt-3 divide-y divide-line border-t border-line">
            {product.variants.map((variant) => (
              <li key={variant.id} className="flex flex-col gap-2.5 py-3">
                <div className="flex items-start justify-between gap-3">
                  <VariantInfo variant={variant} notice={notice} />
                  <Price variant={variant} />
                </div>
                {canOrder && (
                  <div className="flex justify-end">
                    <AddToCart variant={variant} product={product} chosen={chosen} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      </article>
    </li>
  )
}

// The admin's "View": the product as a customer's card shows it, with the whole description.
// `product` is in the browse shape (variants carry `price`, `breaks`; image in `image_url`).
export function ProductPreview({ product }) {
  const [chosen, setChosen] = useState({})
  return (
    <article className="overflow-hidden rounded-2xl border border-line bg-white">
      <Thumb product={product} className="aspect-video w-full text-3xl" placeholderClassName="h-24 w-full text-2xl" />
      <div className="p-5">
        <h3 className="text-lg leading-snug tracking-[-0.01em]">{product.name}</h3>
        {product.description_rich?.content?.length ? (
          <div className="mt-3">
            <RichText doc={product.description_rich} preview />
          </div>
        ) : (
          product.description && <p className="mt-1 whitespace-pre-line text-sm text-muted">{product.description}</p>
        )}
        <OptionPicker product={product} chosen={chosen} onChange={setChosen} />
        <ul className="mt-3 divide-y divide-line border-t border-line">
          {product.variants.map((variant) => (
            <li key={variant.id} className="flex items-start justify-between gap-3 py-3">
              <VariantInfo variant={variant} notice={0} />
              <Price variant={variant} />
            </li>
          ))}
        </ul>
      </div>
    </article>
  )
}

// One drop-down per option ("Cut: Uncut / Thin 14mm"). Nothing is chosen for them: the
// customer picks, so nobody gets sliced bread they didn't ask for.
export function OptionPicker({ product, chosen, onChange, className = 'mt-3' }) {
  const id = useId()
  if (!product.options?.length) return null
  return (
    <div className={`flex flex-wrap gap-3 ${className}`}>
      {product.options.map((option, i) => (
        <div key={option.name} className="min-w-[180px] flex-1 sm:max-w-[260px] sm:flex-none">
          <label htmlFor={`${id}-${i}`} className="mb-1 block text-xs font-bold text-ink">
            {option.name}
          </label>
          <select
            id={`${id}-${i}`}
            value={chosen[option.name] || ''}
            onChange={(e) => onChange({ ...chosen, [option.name]: e.target.value || undefined })}
            className={`block min-h-11 w-full rounded-[10px] border bg-white px-3 text-sm text-ink focus:border-ink focus:outline-none ${chosen[option.name] ? 'border-line' : 'border-primary/40'}`}
          >
            <option value="">Choose…</option>
            {option.choices.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
      ))}
    </div>
  )
}

function CategoryHeading({ category }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <h2 id={`h-${category.id}`} className="text-xl tracking-[-0.02em]">
        {category.name}
      </h2>
      <p className="text-sm text-muted">
        {category.products.length} {category.products.length === 1 ? 'product' : 'products'}
      </p>
    </div>
  )
}

// The product's photo, or its initials on a soft tile of the brand colour.
export function Thumb({ product, className = '', placeholderClassName }) {
  if (product.image_url) {
    return <img src={product.image_url} alt="" loading="lazy" className={`flex-none bg-canvas object-cover ${className}`} />
  }
  return (
    <div aria-hidden="true" className={`flex flex-none items-center justify-center bg-primary/10 font-extrabold tracking-[-0.03em] text-primary ${placeholderClassName || className}`}>
      {initials(product.name)}
    </div>
  )
}

// The card shows one line of the description; "More details" opens all of it, formatted.
function hasMoreDetails(product) {
  const blocks = product.description_rich?.content || []
  return product.description.length > 80 || blocks.length > 1 || blocks.some((b) => b.type !== 'paragraph') || JSON.stringify(blocks).includes('"marks"')
}

function ProductTitle({ product }) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <h3 className="text-base leading-snug tracking-[-0.01em]">
        {product.name}
        {product.only_some_customers && <span className="ml-2 inline-block rounded-full bg-tint px-2.5 py-0.5 align-middle text-xs font-bold text-primary">Only some customers</span>}
      </h3>
      {product.description && <p className="mt-0.5 line-clamp-1 text-sm text-muted">{product.description}</p>}
      {hasMoreDetails(product) && (
        <>
          <button
            type="button"
            onClick={() => setOpen(true)}
            aria-label={`More details about ${product.name}`}
            className="-ml-1 inline-flex min-h-9 items-center px-1 text-sm font-bold text-primary hover:underline"
          >
            More details
          </button>
          <Dialog open={open} onClose={() => setOpen(false)} title={product.name} wide>
            {product.image_url && <img src={product.image_url} alt="" className="mb-5 aspect-[16/9] w-full rounded-xl object-cover" />}
            <RichText doc={product.description_rich} />
            <div className="mt-6 flex justify-end">
              <Button variant="outline" onClick={() => setOpen(false)}>
                Close
              </Button>
            </div>
          </Dialog>
        </>
      )}
    </div>
  )
}

function VariantInfo({ variant, notice }) {
  return (
    <div className="min-w-0">
      <p className="text-sm font-bold text-ink">{variant.name}</p>
      <p className="text-xs text-muted">
        {packText(variant)} · {variant.sku}
      </p>
      {(variant.breaks.length > 0 || variant.notice_days > notice) && (
        <p className="mt-1.5 flex flex-wrap gap-1.5">
          {variant.breaks.map((b) => (
            <span key={b.min_qty} className="rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-bold text-primary">
              {b.min_qty}+ {money(b.price)} each
            </span>
          ))}
          {variant.notice_days > notice && (
            <span className="rounded-full bg-warning-bg px-2.5 py-0.5 text-xs font-bold text-warning" title={`Order by ${cutoffText(variant.notice_days, variant.closes_at)}`}>
              Order {variant.notice_days} {variant.notice_days === 1 ? 'day' : 'days'} ahead
            </span>
          )}
        </p>
      )}
    </div>
  )
}

function Price({ variant }) {
  return (
    <div className="shrink-0 text-right">
      <p className="text-[15px] font-extrabold tabular-nums tracking-[-0.01em] text-ink">{money(variant.price)}</p>
      <p className={`text-xs font-bold ${variant.gst_applicable ? 'text-muted' : 'text-success'}`}>{variant.gst_applicable ? '+ GST' : 'GST-free'}</p>
    </div>
  )
}

// chosen: the customer's choices for a product with options ({} when it has none).
export function AddToCart({ variant, product, chosen = {}, qty: addQty = 1, label }) {
  const cart = useCart()
  const missing = missingOption(product, chosen)
  const picked = missing ? {} : Object.fromEntries((product.options || []).map((o) => [o.name, chosen[o.name]]))
  const key = lineKey(variant.id, picked)
  const name = [product.name, variant.name, optionsText(picked)].filter(Boolean).join(' ')
  const qty = missing ? 0 : cart.qty(key)
  if (qty === 0) {
    return (
      <button
        type="button"
        disabled={Boolean(missing)}
        onClick={() => cart.setQty(key, addQty)}
        aria-label={missing ? `Choose ${missing.name.toLowerCase()} for ${product.name} first` : `Add ${addQty > 1 ? `${addQty} ` : ''}${name} to cart`}
        className="inline-flex min-h-11 min-w-[138px] items-center justify-center rounded-[10px] border border-primary/30 bg-primary/10 px-4 text-sm font-bold text-primary transition-colors hover:bg-primary hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:border-line disabled:bg-canvas disabled:text-muted"
      >
        {missing ? `Choose ${missing.name.toLowerCase()}` : label || 'Add'}
      </button>
    )
  }
  return <QtyStepper value={qty} onChange={(n) => cart.setQty(key, n)} label={name} />
}
