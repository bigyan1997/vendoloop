import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { apiDelete, apiPatch, apiPost } from '../../shared/api'
import { isOwner, useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import { CheckboxField, ConfirmDialog, Loading, PageHeader, Section, Toggle } from '../../shared/components/ui'
import useApi from '../../shared/useApi'
import RichText from '../../portal/RichText'
import { ErrorAlert } from '../pricing/shared'
import RichEditor from '../richtext/RichEditor'
import { slugify, useRefreshMenu } from './helpers'

// /admin/pages/new and /admin/pages/<id>
export default function PageEditorPage() {
  const { id } = useParams()
  const page = useApi(id ? `pages/${id}` : null)
  const all = useApi('pages/')
  const [savedAt, setSavedAt] = useState(null)

  if (id && page.status === 'loading') return <Loading />
  if (id && page.status === 'error') return <ErrorAlert error={page.error} />
  if (all.status === 'loading') return <Loading />
  const others = (all.data || []).filter((p) => String(p.id) !== String(id))
  return (
    <Editor
      key={page.data?.updated_at || 'new'}
      page={page.data}
      others={others}
      saved={Boolean(savedAt) && savedAt === page.data?.updated_at}
      onSaved={(data) => {
        setSavedAt(data.updated_at)
        page.setData(data)
      }}
    />
  )
}

function Editor({ page, others, saved, onSaved }) {
  const { me } = useAuth()
  const owner = isOwner(me)
  const navigate = useNavigate()
  const refreshMenu = useRefreshMenu()
  const isNew = !page
  const [form, setForm] = useState(() => ({
    title: page?.title || '',
    slug: page?.slug || '',
    status: page?.status || 'draft',
    in_header: page?.in_header ?? true,
    in_footer: page?.in_footer ?? false,
  }))
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [content, setContent] = useState(() => page?.content || { type: 'doc', content: [] })
  const [images, setImages] = useState(() => Object.fromEntries((page?.images || []).map((i) => [i.id, i.url])))
  const [mode, setMode] = useState('edit')
  const [dirty, setDirty] = useState(false)
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const [confirmDelete, setConfirmDelete] = useState(false)
  const fields = state.error?.fieldErrors?.() || {}

  // Warn before closing the tab or reloading with unsaved changes.
  useEffect(() => {
    if (!dirty) return
    const warn = (e) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  function change(update) {
    setForm(update)
    setDirty(true)
  }

  async function save(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    const body = { ...form, content }
    try {
      if (isNew) {
        const created = await apiPost('pages/', body)
        setDirty(false)
        refreshMenu()
        navigate(`/admin/pages/${created.id}`, { replace: true })
      } else {
        const saved = await apiPatch(`pages/${page.id}`, body)
        setDirty(false)
        refreshMenu()
        onSaved(saved) // remounts the editor with the saved page
      }
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  async function remove() {
    await apiDelete(`pages/${page.id}`)
    refreshMenu()
    navigate('/admin/pages', { replace: true })
  }

  return (
    <>
      <Link to="/admin/pages" className="inline-flex min-h-11 items-center text-sm font-bold text-primary hover:underline">
        ← All pages
      </Link>
      <PageHeader
        eyebrow="Website · Page"
        title={isNew ? 'New page' : page.title}
        intro={isNew ? 'Write it like a document. It stays a draft until you publish it.' : `Address: /pages/${page.slug}`}
        actions={
          !isNew &&
          page.status === 'published' && (
            <a
              href={`/pages/${page.slug}`}
              target="_blank"
              rel="noopener"
              className="inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40"
            >
              View page
            </a>
          )
        }
      />

      <form onSubmit={save} noValidate className="mt-8 flex flex-col gap-6">
        {saved && <Alert tone="success">Saved.{page.status === 'published' ? ' It’s live on your site.' : ' It’s still a draft: visitors can’t see it yet.'}</Alert>}
        {!owner && <Alert tone="warning">Only the owner can change pages. You can see this one here.</Alert>}
        {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}
        <fieldset disabled={!owner} className="flex min-w-0 flex-col gap-6">
          <Section title="Page">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                label="Title"
                maxLength={80}
                value={form.title}
                error={fields.title}
                onChange={(e) => change({ ...form, title: e.target.value, slug: slugTouched ? form.slug : slugify(e.target.value) })}
              />
              <Field
                label="Address"
                maxLength={60}
                value={form.slug}
                error={fields.slug}
                hint={`Shown as /pages/${form.slug || 'your-page'}. Lowercase letters, numbers and hyphens.`}
                onChange={(e) => {
                  setSlugTouched(true)
                  change({ ...form, slug: e.target.value.toLowerCase() })
                }}
              />
            </div>
            <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-start sm:gap-10">
              <div>
                <p className="mb-1.5 text-sm font-bold text-ink">Status</p>
                <Toggle
                  label="Status"
                  value={form.status}
                  onChange={(status) => change({ ...form, status })}
                  options={[
                    { value: 'draft', label: 'Draft' },
                    { value: 'published', label: 'Published' },
                  ]}
                />
              </div>
              <div className="flex flex-col gap-1">
                <CheckboxField label="Show in the top menu" checked={form.in_header} onChange={(e) => change({ ...form, in_header: e.target.checked })} />
                <CheckboxField label="Link in the footer" checked={form.in_footer} onChange={(e) => change({ ...form, in_footer: e.target.checked })} />
              </div>
            </div>
          </Section>

          <Section
            title="Content"
            intro="Type your page, and use the toolbar for headings, lists, links, photos and buttons. Preview shows it as visitors will see it."
            actions={<Toggle label="Edit or preview" value={mode} onChange={setMode} options={[{ value: 'edit', label: 'Edit' }, { value: 'preview', label: 'Preview' }]} />}
          >
            {fields.content && <Alert>{fields.content}</Alert>}
            {mode === 'preview' && (
              <div className="overflow-hidden rounded-xl border border-line">
                <div className="bg-ink px-6 py-8">
                  <p className="text-3xl font-extrabold tracking-[-0.04em] text-white">{form.title || 'Page title'}</p>
                </div>
                <div className="bg-canvas px-6 py-8">
                  <RichText doc={content} photoUrl={(attrs) => images[attrs.image]} preview />
                </div>
              </div>
            )}
            {/* Kept on screen (just hidden) during Preview, so undo history survives. */}
            <div className={mode === 'preview' ? 'hidden' : ''}>
              <RichEditor
                content={content}
                editable={owner}
                pageId={page?.id}
                images={images}
                onImage={(img) => setImages((all) => ({ ...all, [img.id]: img.url }))}
                otherPages={others}
                onChange={(doc) => {
                  setContent(doc)
                  setDirty(true)
                }}
              />
            </div>
          </Section>
        </fieldset>

        {owner && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            {!isNew ? (
              <Button variant="ghost" className="text-danger" onClick={() => setConfirmDelete(true)}>
                Delete page
              </Button>
            ) : (
              <span />
            )}
            <Button type="submit" busy={state.busy}>
              {isNew ? 'Create page' : 'Save page'}
            </Button>
          </div>
        )}
      </form>

      {!isNew && (
        <ConfirmDialog
          open={confirmDelete}
          onClose={() => setConfirmDelete(false)}
          title={`Delete “${page.title}”?`}
          confirmLabel="Delete page"
          tone="danger"
          onConfirm={remove}
        >
          The page and its photos are deleted for good, and it disappears from your site’s menu.
        </ConfirmDialog>
      )}
    </>
  )
}
