import { EditorContent, useEditor, useEditorState } from '@tiptap/react'
import { Placeholder } from '@tiptap/extensions'
import StarterKit from '@tiptap/starter-kit'
import { useEffect, useMemo, useRef, useState } from 'react'
import { apiUpload } from '../../shared/api'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { Dialog, SelectField } from '../../shared/components/ui'
import { allowedHref, BUTTON_LINKS, normaliseHref } from '../../portal/pageLinks'
import { EditorExtras } from './context'
import { PageButton, Photo } from './extensions'

const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_PHOTO_MB = 5

// The rich-text editor: type like a document, use the toolbar (or Ctrl+B, Ctrl+I, Ctrl+U).
// variant "page": headings, quotes, lines, photos and buttons too (pages/content.py).
// variant "simple": text, lists and links only (product descriptions, About you).
// Saves JSON through onChange; the server checks it again (common/richtext.py).
// Big library, so it's only loaded on screens that use it (see RichTextField.jsx).
export default function RichEditor({
  content,
  onChange,
  editable = true,
  variant = 'page',
  label = 'Page content',
  labelledBy,
  placeholder = 'Start writing…',
  pageId = null,
  images = {},
  onImage = () => {},
  otherPages = [],
}) {
  const page = variant === 'page'
  const linkOptions = useMemo(
    () => [
      ...BUTTON_LINKS.map((b) => ({ value: b.value, label: b.label })),
      ...otherPages.map((p) => ({ value: `/pages/${p.slug}`, label: `Page: ${p.title}` })),
    ],
    [otherPages],
  )
  // The editor is made once; this keeps its update handler pointing at the latest onChange.
  const changed = useRef(onChange)
  useEffect(() => {
    changed.current = onChange
  })

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: page ? { levels: [2, 3] } : false,
        blockquote: page ? undefined : false,
        horizontalRule: page ? undefined : false,
        code: false,
        codeBlock: false,
        strike: false,
        link: {
          openOnClick: false,
          autolink: true,
          linkOnPaste: true,
          defaultProtocol: 'https',
          isAllowedUri: (url) => allowedHref(url),
          HTMLAttributes: { rel: 'noopener noreferrer nofollow', target: null },
        },
      }),
      Placeholder.configure({ placeholder }),
      ...(page ? [Photo, PageButton] : []),
    ],
    // An empty document isn't valid in the editor, so it starts with one empty line.
    content: content?.content?.length ? content : '',
    editable,
    shouldRerenderOnTransaction: false,
    editorProps: {
      attributes: {
        ...(labelledBy ? { 'aria-labelledby': labelledBy } : { 'aria-label': label }),
        'aria-multiline': 'true',
        role: 'textbox',
        class: page ? '' : 'simple',
      },
    },
    onUpdate: ({ editor }) => changed.current(editor.getJSON()),
  })

  return (
    <EditorExtras.Provider value={{ images, linkOptions }}>
      <div className="page-editor overflow-hidden rounded-xl border border-line bg-white focus-within:border-ink/40">
        {editable && editor && <Toolbar editor={editor} page={page} pageId={pageId} onImage={onImage} otherPages={otherPages} />}
        <EditorContent editor={editor} className={page ? 'px-5 py-5 sm:px-7' : 'px-4 py-3'} />
      </div>
    </EditorExtras.Provider>
  )
}

const STYLES = [
  { value: 'paragraph', label: 'Normal text' },
  { value: 'h2', label: 'Heading' },
  { value: 'h3', label: 'Small heading' },
]

function Toolbar({ editor, page, pageId, onImage, otherPages }) {
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      style: e.isActive('heading', { level: 2 }) ? 'h2' : e.isActive('heading', { level: 3 }) ? 'h3' : 'paragraph',
      bold: e.isActive('bold'),
      italic: e.isActive('italic'),
      underline: e.isActive('underline'),
      bulletList: e.isActive('bulletList'),
      orderedList: e.isActive('orderedList'),
      blockquote: e.isActive('blockquote'),
      link: e.isActive('link'),
      canUndo: e.can().undo(),
      canRedo: e.can().redo(),
    }),
  })
  const [linkOpen, setLinkOpen] = useState(false)
  const [photo, setPhoto] = useState({ busy: false, error: '' })
  const fileInput = useRef(null)
  const chain = () => editor.chain().focus()
  // Photos, buttons and lines go after a selected photo or button, never in place of it.
  const insertBlock = (content) => {
    const { selection } = editor.state
    if (selection.node) chain().insertContentAt(selection.to, content).run()
    else chain().insertContent(content).run()
  }

  function setStyle(value) {
    if (value === 'paragraph') chain().setParagraph().run()
    else chain().setHeading({ level: value === 'h2' ? 2 : 3 }).run()
  }

  async function pickedPhoto(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    if (!PHOTO_TYPES.includes(file.type)) return setPhoto({ busy: false, error: 'Choose a JPG, PNG or WebP image.' })
    if (file.size > MAX_PHOTO_MB * 1024 * 1024) return setPhoto({ busy: false, error: `That image is too big. Keep it under ${MAX_PHOTO_MB} MB.` })
    setPhoto({ busy: true, error: '' })
    try {
      const img = await apiUpload(`pages/${pageId}/images`, file)
      onImage(img)
      insertBlock({ type: 'photo', attrs: { image: img.id, alt: '', caption: '' } })
      setPhoto({ busy: false, error: '' })
    } catch (error) {
      setPhoto({ busy: false, error: error.fieldErrors?.().file || error.message })
    }
  }

  return (
    <div className="sticky top-0 z-10 border-b border-line bg-white">
      <div role="toolbar" aria-label="Formatting" className="flex flex-wrap items-center gap-1 px-2 py-2">
        {page && (
          <>
            <label className="sr-only" htmlFor="page-text-style">
              Text style
            </label>
            <select
              id="page-text-style"
              value={state.style}
              onChange={(e) => setStyle(e.target.value)}
              className="min-h-11 rounded-lg border border-line bg-white px-3 text-[15px] font-semibold text-ink"
            >
              {STYLES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
            <Divider />
          </>
        )}
        <Tool label="Bold (Ctrl+B)" active={state.bold} onClick={() => chain().toggleBold().run()}>
          <span className="text-[17px] font-extrabold">B</span>
        </Tool>
        <Tool label="Italic (Ctrl+I)" active={state.italic} onClick={() => chain().toggleItalic().run()}>
          <span className="font-serif text-[18px] italic">I</span>
        </Tool>
        <Tool label="Underline (Ctrl+U)" active={state.underline} onClick={() => chain().toggleUnderline().run()}>
          <span className="text-[17px] font-semibold underline underline-offset-2">U</span>
        </Tool>
        <Divider />
        <Tool label="Bullet list" active={state.bulletList} onClick={() => chain().toggleBulletList().run()}>
          <Icon>
            <path d="M8 5h9M8 10h9M8 15h9" />
            <circle cx="4" cy="5" r="0.6" fill="currentColor" />
            <circle cx="4" cy="10" r="0.6" fill="currentColor" />
            <circle cx="4" cy="15" r="0.6" fill="currentColor" />
          </Icon>
        </Tool>
        <Tool label="Numbered list" active={state.orderedList} onClick={() => chain().toggleOrderedList().run()}>
          <Icon>
            <path d="M8 5h9M8 10h9M8 15h9" />
            <path d="M3 4l1-.5V7M3 9.5c.3-.4 1.7-.6 1.7.4 0 .7-1.7 1.4-1.7 2.1h1.8" strokeWidth="1.2" />
          </Icon>
        </Tool>
        {page && (
          <>
            <Tool label="Quote" active={state.blockquote} onClick={() => chain().toggleBlockquote().run()}>
              <Icon>
                <path d="M4 5v10M8 6h8M8 10h8M8 14h5" />
              </Icon>
            </Tool>
            <Tool label="Divider line" onClick={() => insertBlock({ type: 'horizontalRule' })}>
              <Icon>
                <path d="M3 10h14" />
              </Icon>
            </Tool>
          </>
        )}
        <Divider />
        <Tool label={state.link ? 'Change link' : 'Add a link'} active={state.link} onClick={() => setLinkOpen(true)}>
          <Icon>
            <path d="M8.5 11.5a3 3 0 004.2 0l2.6-2.6a3 3 0 00-4.2-4.2l-1 1" />
            <path d="M11.5 8.5a3 3 0 00-4.2 0l-2.6 2.6a3 3 0 004.2 4.2l1-1" />
          </Icon>
        </Tool>
        {page && (
          <>
        <Tool
          label={pageId ? 'Add a photo' : 'Create the page first to add photos'}
          disabled={!pageId || photo.busy}
          onClick={() => fileInput.current.click()}
        >
          <Icon>
            <rect x="3" y="4" width="14" height="12" rx="2" />
            <circle cx="7.5" cy="8.5" r="1.3" />
            <path d="M17 13l-4-4-7 7" />
          </Icon>
        </Tool>
        <Tool
          label="Add a button"
          onClick={() => insertBlock({ type: 'button', attrs: { label: 'Apply for a trade account', link: 'apply' } })}
        >
          <Icon>
            <rect x="2.5" y="6" width="15" height="8" rx="2.5" />
            <path d="M7 10h6" />
          </Icon>
        </Tool>
          </>
        )}
        <Divider />
        <Tool label="Undo (Ctrl+Z)" disabled={!state.canUndo} onClick={() => chain().undo().run()}>
          <Icon>
            <path d="M7 6L3.5 9.5 7 13" />
            <path d="M4 9.5h7.5a4.5 4.5 0 010 9H9" />
          </Icon>
        </Tool>
        <Tool label="Redo (Ctrl+Shift+Z)" disabled={!state.canRedo} onClick={() => chain().redo().run()}>
          <Icon>
            <path d="M13 6l3.5 3.5L13 13" />
            <path d="M16 9.5H8.5a4.5 4.5 0 000 9H11" />
          </Icon>
        </Tool>
        <input ref={fileInput} type="file" accept={PHOTO_TYPES.join(',')} className="sr-only" tabIndex={-1} aria-hidden="true" onChange={pickedPhoto} />
      </div>
      {page && !pageId && <p className="px-3 pb-2 text-sm text-muted">Photos can be added once the page is created.</p>}
      {photo.busy && (
        <p role="status" className="px-3 pb-2 text-sm text-muted">
          Uploading photo…
        </p>
      )}
      {photo.error && (
        <div className="px-3 pb-3">
          <Alert>{photo.error}</Alert>
        </div>
      )}
      <LinkDialog open={linkOpen} onClose={() => setLinkOpen(false)} editor={editor} otherPages={otherPages} />
    </div>
  )
}

function LinkDialog({ open, onClose, editor, otherPages }) {
  return (
    <Dialog open={open} onClose={onClose} title={editor.isActive('link') ? 'Change link' : 'Add a link'}>
      {open && <LinkForm editor={editor} otherPages={otherPages} onDone={onClose} />}
    </Dialog>
  )
}

const SITE_LINKS = [
  { value: '', label: 'Choose…' },
  { value: '/welcome#apply', label: 'Apply for a trade account' },
  { value: '/login', label: 'Customer login' },
  { value: '/welcome', label: 'Home page' },
]

function LinkForm({ editor, otherPages, onDone }) {
  const current = editor.getAttributes('link').href || ''
  const { from, to } = editor.state.selection
  const hasText = from !== to || editor.isActive('link')
  const [address, setAddress] = useState(current.startsWith('/') ? '' : current)
  const [page, setPage] = useState(current.startsWith('/') ? current : '')
  const [label, setLabel] = useState('')
  const [error, setError] = useState('')
  const pageOptions = [...SITE_LINKS, ...otherPages.map((p) => ({ value: `/pages/${p.slug}`, label: `Page: ${p.title}` }))]

  function save() {
    const href = page || normaliseHref(address)
    if (!href || !allowedHref(href)) {
      setError('Use a web address starting with https://, an email address, a phone number, or choose a page.')
      return
    }
    const chain = editor.chain().focus()
    if (hasText) {
      chain.extendMarkRange('link').setLink({ href }).run()
    } else {
      const text = label.trim() || address.trim() || pageOptions.find((o) => o.value === page)?.label || href
      chain.insertContent({ type: 'text', text, marks: [{ type: 'link', attrs: { href } }] }).run()
    }
    onDone()
  }

  function remove() {
    editor.chain().focus().extendMarkRange('link').unsetLink().run()
    onDone()
  }

  return (
    // Not a <form>: the editor already sits inside the page's form. Enter saves.
    <div
      className="flex flex-col gap-4"
      onKeyDown={(e) => {
        if (e.key === 'Enter' && e.target.tagName === 'INPUT') {
          e.preventDefault()
          save()
        }
      }}
    >
      {!hasText && (
        <Field label="Text to show" maxLength={200} value={label} onChange={(e) => setLabel(e.target.value)} hint="Or select some words first, then add the link." />
      )}
      <Field
        label="Web address, email or phone"
        placeholder="https://instagram.com/yourbusiness"
        value={address}
        onChange={(e) => {
          setAddress(e.target.value)
          setPage('')
          setError('')
        }}
        hint="Websites open in a new tab."
      />
      <SelectField
        label="Or a page on your site"
        options={pageOptions}
        value={page}
        onChange={(e) => {
          setPage(e.target.value)
          if (e.target.value) setAddress('')
          setError('')
        }}
      />
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {editor.isActive('link') ? (
          <Button variant="ghost" className="text-danger" onClick={remove}>
            Remove link
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button onClick={save}>Save link</Button>
        </div>
      </div>
    </div>
  )
}

function Tool({ label, active, disabled, onClick, children }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active === undefined ? undefined : active}
      disabled={disabled}
      onMouseDown={(e) => e.preventDefault()} // keep the text selection
      onClick={onClick}
      className={`inline-flex size-11 items-center justify-center rounded-lg text-ink transition-colors disabled:opacity-35 ${active ? 'bg-ink text-white' : 'hover:bg-ink/5'}`}
    >
      {children}
    </button>
  )
}

function Icon({ children }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {children}
    </svg>
  )
}

function Divider() {
  return <span aria-hidden="true" className="mx-1 h-6 w-px bg-line" />
}
