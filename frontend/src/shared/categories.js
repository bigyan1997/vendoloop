// Categories form a tree up to 3 levels deep (Breads > Loaves > Sourdough). The API sends a
// flat list where each category has `parent` (an id, or null at the top).

// The list in tree order (each parent followed by its children), each with its `depth`
// (0 = top level) and `path` ("Breads / Loaves") filled in if the API didn't send one.
export function inTreeOrder(categories) {
  const list = categories || []
  const ids = new Set(list.map((c) => c.id))
  const children = new Map()
  for (const c of list) {
    const parent = ids.has(c.parent) ? c.parent : null
    if (!children.has(parent)) children.set(parent, [])
    children.get(parent).push(c)
  }
  const out = []
  const walk = (parent, depth, names) => {
    for (const c of children.get(parent) || []) {
      const path = [...names, c.name]
      out.push({ ...c, depth, path: c.path || path.join(' / ') })
      walk(c.id, depth + 1, path)
    }
  }
  walk(null, 0, [])
  return out
}

// The ids of this category and every category under it.
export function branchIds(categories, rootId) {
  const ids = new Set([Number(rootId)])
  let grew = true
  while (grew) {
    grew = false
    for (const c of categories || []) {
      if (c.parent !== null && ids.has(c.parent) && !ids.has(c.id)) {
        ids.add(c.id)
        grew = true
      }
    }
  }
  return ids
}

// Options for a <select>, in tree order and named by path, e.g. "Breads / Loaves".
export function categoryOptions(categories, { hiddenNote = false } = {}) {
  return inTreeOrder(categories).map((c) => ({
    value: String(c.id),
    label: hiddenNote && !c.is_active ? `${c.path} (hidden)` : c.path,
  }))
}
