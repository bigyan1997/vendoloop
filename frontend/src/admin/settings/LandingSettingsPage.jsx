import { useState } from 'react'
import { apiPatch } from '../../shared/api'
import { isOwner, useAuth } from '../../shared/auth'
import Alert from '../../shared/components/Alert'
import Button from '../../shared/components/Button'
import Field from '../../shared/components/Field'
import ImageUpload from '../../shared/components/ImageUpload'
import { Loading, PageHeader, Section, TextAreaField } from '../../shared/components/ui'
import { useTenant } from '../../shared/tenant'
import useApi from '../../shared/useApi'
import { ErrorAlert } from '../pricing/shared'
import RichTextField from '../richtext/RichTextField'

const MAX_AREAS = 20

// /admin/landing: the words on the public front page of their site (portal/LandingPage.jsx).
export default function LandingSettingsPage() {
  const { me } = useAuth()
  const owner = isOwner(me)
  const landing = useApi('tenant-settings/landing')
  const [saved, setSaved] = useState(false)
  const { tenant, update } = useTenant()

  return (
    <>
      <PageHeader
        eyebrow="Settings"
        title="Landing page"
        intro="The front page of your ordering site, for people who aren’t signed in. New customers apply for a trade account from it."
        actions={
          <a
            href="/welcome"
            target="_blank"
            rel="noopener"
            className="inline-flex min-h-11 items-center rounded-[10px] border border-line bg-white px-5 font-bold text-ink hover:border-ink/40"
          >
            View your page
          </a>
        }
      />
      <div className="mt-8 flex flex-col gap-6">
        {saved && <Alert tone="success">Saved. Your landing page is updated.</Alert>}
        {!owner && <Alert tone="warning">Only the owner can change the landing page. You can see it here.</Alert>}
        <Section title="Cover photo" intro="A wide photo shown under the top of your page: your team, your van, your products. Optional.">
          <ImageUpload
            path="tenant-settings/cover"
            url={tenant.landing?.cover_url}
            label="Cover photo"
            shape="wide"
            maxMb={5}
            canEdit={owner}
            hint="JPG, PNG or WebP, up to 5 MB. Landscape works best, at least 1600 pixels wide."
            onChange={(data) => update({ landing: { ...tenant.landing, cover_url: data.cover_url } })}
          />
        </Section>
        {landing.status === 'loading' && <Loading />}
        {landing.status === 'error' && <ErrorAlert error={landing.error} />}
        {landing.status === 'ready' && (
          <LandingForm key={JSON.stringify(landing.data)} settings={landing.data} canEdit={owner} onSaved={(data) => {
              landing.setData(data)
              setSaved(true)
            }}
          />
        )}
      </div>
    </>
  )
}

function LandingForm({ settings, canEdit, onSaved }) {
  const [form, setForm] = useState(settings)
  const [areas, setAreas] = useState(settings.landing_delivery_areas.length ? settings.landing_delivery_areas : [{ area: '', days: '' }])
  const [state, setState] = useState({ busy: false, error: null, saved: false })
  const fields = state.error?.fieldErrors?.() || {}

  const bind = (key) => ({
    value: form[key],
    disabled: !canEdit,
    onChange: (e) => setForm({ ...form, [key]: e.target.value }),
    error: fields[key],
  })

  function setArea(i, key, value) {
    setAreas(areas.map((row, j) => (j === i ? { ...row, [key]: value } : row)))
  }

  async function submit(event) {
    event.preventDefault()
    setState({ busy: true, error: null, saved: false })
    try {
      const saved = await apiPatch('tenant-settings/landing', { ...form, landing_delivery_areas: areas })
      onSaved(saved)
    } catch (error) {
      setState({ busy: false, error, saved: false })
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      {state.error && !Object.keys(fields).length && <ErrorAlert error={state.error} />}

      <Section title="Top of the page" intro="Leave any of these blank to use the standard wording.">
        <div className="grid gap-4">
          <Field label="Small line above the headline" placeholder="Wholesale supply" maxLength={80} hint="e.g. “Bakery supply · Sydney”" {...bind('landing_eyebrow')} />
          <Field
            label="Headline"
            placeholder="Wholesale ordering, made simple."
            maxLength={100}
            hint="Short and bold. The last word is shown in your brand colour."
            {...bind('landing_headline')}
          />
          <TextAreaField label="Intro" maxLength={400} rows={3} hint="One or two sentences: what you supply and who to." {...bind('landing_intro')} />
        </div>
      </Section>

      <Section title="About you" intro="Shown in its own section. Leave blank to leave the section out.">
        <RichTextField
          label="About your business"
          editable={canEdit}
          placeholder="Who you are, what you make, what makes you different."
          content={form.landing_about}
          error={fields.landing_about}
          onChange={(doc) => setForm((f) => ({ ...f, landing_about: doc }))}
        />
      </Section>

      <Section title="Where you deliver" intro="Each area and the days you deliver there. Leave it empty to hide the list.">
        {fields.landing_delivery_areas && <Alert>{fields.landing_delivery_areas}</Alert>}
        <ul className="flex flex-col gap-3">
          {areas.map((row, i) => (
            <li key={i} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
              <Field label="Area" placeholder="e.g. Inner West" maxLength={80} disabled={!canEdit} value={row.area} onChange={(e) => setArea(i, 'area', e.target.value)} />
              <Field label="Days" placeholder="e.g. Mon – Sat" maxLength={80} disabled={!canEdit} value={row.days} onChange={(e) => setArea(i, 'days', e.target.value)} />
              {canEdit && (
                <Button variant="ghost" onClick={() => setAreas(areas.filter((_, j) => j !== i))} aria-label={`Remove ${row.area || 'this area'}`}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
        {canEdit && areas.length < MAX_AREAS && (
          <div className="mt-4">
            <Button variant="outline" onClick={() => setAreas([...areas, { area: '', days: '' }])}>
              Add an area
            </Button>
          </div>
        )}
      </Section>

      <Section title="Contact details" intro="Shown on the page so customers can reach you. Both are optional.">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Phone" type="tel" maxLength={20} placeholder="02 9123 4567" {...bind('landing_phone')} />
          <Field label="Email" type="email" maxLength={254} placeholder="orders@yourbusiness.com.au" {...bind('landing_email')} />
        </div>
      </Section>

      {canEdit && (
        <div className="flex justify-end">
          <Button type="submit" busy={state.busy}>
            Save landing page
          </Button>
        </div>
      )}
    </form>
  )
}
