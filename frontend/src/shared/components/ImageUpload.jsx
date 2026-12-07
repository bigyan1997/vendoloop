import { useId, useRef, useState } from 'react'
import { apiDelete, apiUpload } from '../api'
import Alert from './Alert'
import Button from './Button'

const TYPES = ['image/jpeg', 'image/png', 'image/webp']

// Pick, upload, replace or remove one picture (logo, cover photo, product photo).
// The quick checks here only save a wasted upload: the server checks everything again,
// redraws the picture and stores a clean copy (backend common/images.py).
export default function ImageUpload({ path, url, onChange, canEdit = true, maxMb, shape = 'square', label, hint }) {
  const input = useRef(null)
  const id = useId()
  const [state, setState] = useState({ busy: false, error: '' })

  async function run(action) {
    setState({ busy: true, error: '' })
    try {
      onChange(await action())
      setState({ busy: false, error: '' })
    } catch (error) {
      setState({ busy: false, error: error.fieldErrors?.().file || error.message })
    }
  }

  function picked(event) {
    const file = event.target.files[0]
    event.target.value = '' // picking the same file again still triggers a change
    if (!file) return
    if (!TYPES.includes(file.type)) return setState({ busy: false, error: 'Choose a JPG, PNG or WebP image.' })
    if (file.size > maxMb * 1024 * 1024) return setState({ busy: false, error: `That image is too big. Keep it under ${maxMb} MB.` })
    run(() => apiUpload(path, file))
  }

  const box = shape === 'wide' ? 'aspect-[21/9] w-full max-w-xl' : 'size-32'
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
      <div className={`${box} flex shrink-0 items-center justify-center overflow-hidden rounded-xl border border-line bg-canvas`}>
        {url ? (
          <img src={url} alt={label} className={`size-full ${shape === 'wide' ? 'object-cover' : 'object-contain p-2'}`} />
        ) : (
          <span className="px-3 text-center text-sm text-muted">No image yet</span>
        )}
      </div>
      <div className="flex flex-col gap-3">
        {hint && <p className="max-w-md text-sm text-muted">{hint}</p>}
        {state.error && <Alert>{state.error}</Alert>}
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            <label htmlFor={id} className="sr-only">
              {label}
            </label>
            <input ref={input} id={id} type="file" accept={TYPES.join(',')} className="sr-only" onChange={picked} />
            <Button variant="outline" busy={state.busy} onClick={() => input.current.click()}>
              {url ? 'Replace' : 'Upload'}
            </Button>
            {url && (
              <Button variant="ghost" disabled={state.busy} onClick={() => run(() => apiDelete(path))}>
                Remove
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
