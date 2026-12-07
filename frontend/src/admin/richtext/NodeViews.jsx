import { NodeViewWrapper } from '@tiptap/react'
import { useContext } from 'react'
import Field from '../../shared/components/Field'
import { SelectField } from '../../shared/components/ui'
import { EditorExtras } from './context'
import { moveNode } from './moveNode'

// The photo and button pieces as they look inside the editor: a small card with its own
// fields, plus move up / move down / remove.

export function PhotoView({ node, updateAttributes, deleteNode, editor, getPos, selected }) {
  const { images } = useContext(EditorExtras)
  const { image, alt, caption } = node.attrs
  const url = images[image]
  const editable = editor.isEditable
  return (
    <NodeViewWrapper className="my-4" data-piece="photo">
      <Piece label="Photo" selected={selected} editable={editable} editor={editor} getPos={getPos} onRemove={deleteNode}>
        <div className="flex flex-col gap-4">
          <div className="overflow-hidden rounded-lg border border-line bg-white">
            {url ? (
              <img src={url} alt={alt} className="max-h-80 w-full object-cover" />
            ) : (
              <p className="p-6 text-sm text-muted">This photo is missing. Remove it and add it again.</p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Description"
              maxLength={200}
              hint="For people who can’t see the photo."
              disabled={!editable}
              value={alt}
              onChange={(e) => updateAttributes({ alt: e.target.value })}
            />
            <Field label="Caption (optional)" maxLength={200} disabled={!editable} value={caption} onChange={(e) => updateAttributes({ caption: e.target.value })} />
          </div>
        </div>
      </Piece>
    </NodeViewWrapper>
  )
}

export function ButtonView({ node, updateAttributes, deleteNode, editor, getPos, selected }) {
  const { linkOptions } = useContext(EditorExtras)
  const editable = editor.isEditable
  const options = linkOptions.some((o) => o.value === node.attrs.link)
    ? linkOptions
    : [...linkOptions, { value: node.attrs.link, label: 'A page that no longer exists' }]
  return (
    <NodeViewWrapper className="my-4" data-piece="button">
      <Piece label="Button" selected={selected} editable={editable} editor={editor} getPos={getPos} onRemove={deleteNode}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Button text" maxLength={40} disabled={!editable} value={node.attrs.label} onChange={(e) => updateAttributes({ label: e.target.value })} />
          <SelectField label="Goes to" options={options} disabled={!editable} value={node.attrs.link} onChange={(e) => updateAttributes({ link: e.target.value })} />
        </div>
      </Piece>
    </NodeViewWrapper>
  )
}

function Piece({ label, selected, editable, editor, getPos, onRemove, children }) {
  return (
    <div contentEditable={false} className={`rounded-xl border bg-canvas/60 p-4 ${selected ? 'border-primary ring-2 ring-primary/30' : 'border-line'}`}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-muted">{label}</p>
        {editable && (
          <div className="flex gap-1">
            <IconButton label={`Move ${label.toLowerCase()} up`} onClick={() => moveNode(editor, getPos(), -1)}>
              <path d="M5 12l5-5 5 5" />
            </IconButton>
            <IconButton label={`Move ${label.toLowerCase()} down`} onClick={() => moveNode(editor, getPos(), 1)}>
              <path d="M5 8l5 5 5-5" />
            </IconButton>
            <IconButton label={`Remove ${label.toLowerCase()}`} onClick={onRemove}>
              <path d="M6 6l8 8M14 6l-8 8" />
            </IconButton>
          </div>
        )}
      </div>
      {children}
    </div>
  )
}

function IconButton({ label, onClick, children }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="inline-flex size-11 items-center justify-center rounded-lg border border-line bg-white text-ink hover:border-ink/40"
    >
      <svg aria-hidden="true" viewBox="0 0 20 20" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        {children}
      </svg>
    </button>
  )
}
