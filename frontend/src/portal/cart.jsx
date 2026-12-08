import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { useAuth } from '../shared/auth'
import { MAX_QTY } from '../shared/components/QtyStepper'
import { parseKey } from './ordering'

// The cart lives in the browser until the order is placed: { items: {key: qty}, date }. The
// key is the size's id, plus the choices for products with options (ordering.js lineKey).
//
// - Only product IDs, quantities and the chosen date are stored: never prices or names. The
//   cart page asks the server for today's prices (orders/quote) every time.
// - One cart per person and customer, and per wholesaler (browser storage is per site).
// - Staff viewing as a customer get a separate cart in this tab only (sessionStorage), so it
//   disappears with the view and never mixes with the customer's own.
const CartContext = createContext(null)
const EMPTY = { items: {}, date: null }
const MAX_LINES = 200

function storageFor(me) {
  const viewing = me?.viewing_as
  const customerId = viewing ? viewing.customer.id : me?.membership?.customer?.id
  if (!me || !customerId) return null
  return {
    store: viewing ? sessionStorage : localStorage,
    key: `vl_cart_${viewing ? 'staff' : 'user'}${me.user.id}_c${customerId}`,
  }
}

function read(target) {
  if (!target) return EMPTY
  try {
    const saved = JSON.parse(target.store.getItem(target.key))
    const items = {}
    for (const [id, qty] of Object.entries(saved?.items || {})) {
      if (id.length <= 400 && parseKey(id) && Number.isInteger(qty) && qty > 0 && qty <= MAX_QTY) items[id] = qty
    }
    const date = /^\d{4}-\d{2}-\d{2}$/.test(saved?.date || '') ? saved.date : null
    return { items, date }
  } catch {
    return EMPTY
  }
}

export function CartProvider({ children }) {
  const { me } = useAuth()
  const target = useMemo(() => storageFor(me), [me])
  const targetKey = target?.key
  const [cart, setCart] = useState(() => ({ key: targetKey, ...read(target) }))

  // A different person or customer (or the view changing) loads their own cart.
  if (cart.key !== targetKey) setCart({ key: targetKey, ...read(target) })
  const current = cart

  const save = useCallback(
    (update) => {
      setCart((prev) => {
        const base = prev.key === targetKey ? prev : { key: targetKey, ...read(target) }
        const next = { ...base, ...update(base) }
        if (target) target.store.setItem(target.key, JSON.stringify({ items: next.items, date: next.date }))
        return next
      })
    },
    [target, targetKey],
  )

  // Another tab changed the same cart.
  useEffect(() => {
    if (!target) return
    const onStorage = (e) => e.key === target.key && setCart({ key: target.key, ...read(target) })
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [target])

  const value = useMemo(() => {
    // key: lineKey(variant id, options); a plain variant id for products without options.
    const setQty = (variantId, qty) =>
      save((c) => {
        const items = { ...c.items }
        if (qty > 0) {
          if (!items[variantId] && Object.keys(items).length >= MAX_LINES) return {}
          items[variantId] = Math.min(qty, MAX_QTY)
        } else delete items[variantId]
        return { items }
      })
    return {
      items: current.items,
      date: current.date,
      count: Object.keys(current.items).length,
      qty: (variantId) => current.items[variantId] || 0,
      setQty,
      setDate: (date) => save(() => ({ date })),
      clear: () => save(() => ({ items: {} })),
    }
  }, [current, save])

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>
}

// null outside a customer's session (e.g. on the landing page).
// eslint-disable-next-line react/only-export-components
export function useCart() {
  return useContext(CartContext)
}
