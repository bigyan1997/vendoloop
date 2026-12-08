// The customer catalogue's category tree, from the browse data: a flat list in tree order
// where each category has `parent` and its own `products` (a product can be in several).

// { byId, roots, ancestors(id), count(id) }. Each node: { ...category, children }.
export function buildCatalogue(categories) {
  const byId = new Map()
  for (const c of categories || []) byId.set(c.id, { ...c, children: [] })
  const roots = []
  for (const node of byId.values()) {
    const parent = node.parent !== null ? byId.get(node.parent) : null
    if (parent) parent.children.push(node)
    else roots.push(node)
  }
  const counts = new Map()
  const productIds = (node) => {
    const ids = new Set(node.products.map((p) => p.id))
    for (const child of node.children) for (const id of productIds(child)) ids.add(id)
    counts.set(node.id, ids.size)
    return ids
  }
  roots.forEach(productIds)
  return {
    byId,
    roots,
    count: (id) => counts.get(id) || 0,
    // Top level first, the category itself last: Breads, Loaves, Sourdough.
    trail(id) {
      const out = []
      for (let node = byId.get(id); node; node = node.parent !== null ? byId.get(node.parent) : null) out.unshift(node)
      return out
    },
  }
}

// What one category's page lists: its own products, then each subcategory's, in tree order.
// Section names are relative to it ("Loaves › Sourdough" on the Breads page).
export function sectionsFor(node) {
  const out = []
  const walk = (n, names) => {
    if (n.products.length) out.push({ id: n.id, name: names.join(' › ') || n.name, products: n.products })
    for (const child of n.children) walk(child, [...names, child.name])
  }
  walk(node, [])
  return out
}

// Every category with products, named by its full path: the "All products" page.
export function allSections(catalogue) {
  return catalogue.roots.flatMap((root) => sectionsFor(root).map((s) => ({ ...s, name: s.id === root.id ? root.name : `${root.name} › ${s.name}` })))
}

// How many different products, wherever they're listed.
export function uniqueProductCount(categories) {
  return new Set((categories || []).flatMap((c) => c.products.map((p) => p.id))).size
}
