import { useState } from 'react'
import { apiDownload, apiUpload } from '../api'
import Alert from './Alert'
import Button from './Button'
import { CheckboxField, Dialog } from './ui'

// Every import (Excel .xlsx or CSV) works the same way on the server: upload -> preview (nothing saved) ->
// upload again to import (all rows or none). This is the one dialog for all of them.
//
// templateName is the download's name without its ending ("vendoloop-products").
// summarise(result) -> the line to show when the file is fine, e.g. "3 products added".
// sources (optional): other systems' files this import also reads, e.g.
//   [{ value: 'b2bwave', label: 'B2B Wave export', intro, inactiveLabel }]; details(result)
//   shows what such a conversion left out.
export default function CsvImportDialog({ open, onClose, title, ...props }) {
  return (
    <Dialog open={open} onClose={onClose} title={title} wide={Boolean(props.sources)}>
      <ImportSteps onClose={onClose} {...props} />
    </Dialog>
  )
}

// Rendered only while the dialog is open, so it starts fresh each time.
function ImportSteps({ intro, paths, templateName, summarise, onClose, onImported, sources, details }) {
  const [file, setFile] = useState(null)
  const [source, setSource] = useState('vendoloop')
  const [inactive, setInactive] = useState(false)
  const [state, setState] = useState({ step: 'choose', busy: false, error: null, result: null })
  const other = sources?.find((s) => s.value === source)
  const reset = () => setState({ step: 'choose', busy: false, error: null, result: null })

  async function run(step) {
    setState((s) => ({ ...s, busy: true, error: null }))
    const fields = other ? { source, include_inactive: inactive ? 'yes' : 'no' } : {}
    try {
      const result = await apiUpload(step === 'commit' ? paths.commit : paths.preview, file, fields)
      setState({ step: step === 'commit' ? 'done' : 'preview', busy: false, error: null, result })
      if (step === 'commit') onImported()
    } catch (error) {
      // A file with problems comes back with the list of errors: show them.
      setState({ step: 'preview', busy: false, error, result: error.data?.errors ? error.data : null })
    }
  }

  const r = state.result
  return (
    <div className="flex flex-col gap-4 text-[15px]">
      {sources && state.step !== 'done' && (
        <fieldset>
          <legend className="text-sm font-bold text-ink">Where is the file from?</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {[{ value: 'vendoloop', label: 'Our template' }, ...sources].map((s) => (
              <label
                key={s.value}
                className={`inline-flex min-h-11 cursor-pointer items-center rounded-[10px] border px-4 text-sm font-bold ${source === s.value ? 'border-ink bg-ink text-white' : 'border-line bg-white text-ink hover:border-ink/40'}`}
              >
                <input
                  type="radio"
                  name="import-source"
                  value={s.value}
                  checked={source === s.value}
                  onChange={() => {
                    setSource(s.value)
                    reset()
                  }}
                  className="sr-only"
                />
                {s.label}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <div className="text-body">{other ? other.intro : intro}</div>
      {other?.inactiveLabel && state.step !== 'done' && (
        <CheckboxField
          label={other.inactiveLabel}
          checked={inactive}
          onChange={(e) => {
            setInactive(e.target.checked)
            reset()
          }}
        />
      )}
      {!other && (
        <p className="flex flex-wrap items-center gap-x-1 text-sm">
          <button
            type="button"
            onClick={() => apiDownload(paths.template, `${templateName}.xlsx`)}
            className="min-h-11 font-bold text-primary hover:underline"
          >
            Download the Excel template
          </button>
          <span className="text-muted">or the</span>
          <button
            type="button"
            onClick={() => apiDownload(`${paths.template}?type=csv`, `${templateName}.csv`)}
            className="min-h-11 font-bold text-primary hover:underline"
          >
            CSV version
          </button>
        </p>
      )}

      {state.step !== 'done' && (
        <div>
          <label htmlFor="csv-file" className="mb-1.5 block text-sm font-bold text-ink">
            Excel or CSV file
          </label>
          <input
            id="csv-file"
            type="file"
            accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
            onChange={(e) => {
              setFile(e.target.files[0] || null)
              reset()
            }}
            className="block w-full text-sm file:mr-3 file:min-h-11 file:rounded-[10px] file:border file:border-line file:bg-white file:px-4 file:font-bold file:text-ink hover:file:border-ink/40"
          />
        </div>
      )}

      {state.error && !r && <Alert>{state.error.message}</Alert>}
      {r && !r.can_import && <Problems result={r} />}
      {r && r.can_import && (
        <Alert tone={state.step === 'done' ? 'success' : 'warning'}>
          {state.step === 'done' ? 'Imported. ' : 'Ready to import. Nothing is saved until you click Import. '}
          {summarise(r)}
        </Alert>
      )}
      {r && details && details(r)}

      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          {state.step === 'done' ? 'Close' : 'Cancel'}
        </Button>
        {state.step === 'choose' && (
          <Button onClick={() => run('preview')} busy={state.busy} disabled={!file}>
            Check file
          </Button>
        )}
        {state.step === 'preview' && r?.can_import && (
          <Button onClick={() => run('commit')} busy={state.busy}>
            Import
          </Button>
        )}
      </div>
    </div>
  )
}

function Problems({ result }) {
  return (
    <div>
      <Alert>
        {result.limit_message ||
          `${result.error_count} ${result.error_count === 1 ? 'problem' : 'problems'} found. Nothing has been saved. Fix the file and check it again.`}
      </Alert>
      {result.errors?.length > 0 && (
        <ul className="mt-3 max-h-56 divide-y divide-line overflow-y-auto rounded-xl border border-line text-sm">
          {result.errors.map((e, i) => (
            <li key={i} className="px-3.5 py-2">
              <span className="font-bold text-ink">Row {e.row}</span> <span className="text-muted">{e.column}</span>: {e.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
