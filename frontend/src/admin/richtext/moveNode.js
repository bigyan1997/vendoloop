// Moves the piece at `pos` one place up (-1) or down (+1) among its neighbours.
export function moveNode(editor, pos, step) {
  const { state, view } = editor
  const node = state.doc.nodeAt(pos)
  const $pos = state.doc.resolve(pos)
  const index = $pos.index()
  const parent = $pos.parent
  if (!node) return
  if (step < 0 && index > 0) {
    const before = parent.child(index - 1)
    view.dispatch(state.tr.delete(pos, pos + node.nodeSize).insert(pos - before.nodeSize, node).scrollIntoView())
  } else if (step > 0 && index < parent.childCount - 1) {
    const after = parent.child(index + 1)
    view.dispatch(state.tr.delete(pos, pos + node.nodeSize).insert(pos + after.nodeSize, node).scrollIntoView())
  }
}
