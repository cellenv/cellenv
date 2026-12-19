import type { Check, ParamSchema, TemplateInfo } from '../../api/types'
import { PARAM, t } from '../../i18n'
import { unit } from '../../app/format'
import { say } from '../safety/DecisionChip'

const FIELD_CHECK: Record<string, string> = { amplitude_ua: 'AMPLITUDE', width_us: 'WIDTH', iti_s: 'RATE', trials: 'RUN_BUDGET' }
const UNIT: Record<string, string> = { amplitude_ua: 'µA', width_us: 'µs', iti_s: t('초', 's'), window_ms: 'ms', baseline_s: t('초', 's'), duration_s: t('초', 's'),
  stim_window_ms: 'ms', rest_ms: 'ms', trials: t('회', '') }

function base(s: ParamSchema): ParamSchema {
  return s.anyOf?.find((x) => x.type !== 'null') ?? s
}

/** Fields generated from the template's JSON schema. Channel lists and input matrices are edited elsewhere. */
export function ParamForm({ tpl, params, onChange, checks, skip }: {
  tpl: TemplateInfo; params: Record<string, unknown>; onChange: (p: Record<string, unknown>) => void
  checks: Check[]; skip: string[]
}) {
  const props = tpl.params.properties
  return (
    <div className="form">
      {Object.entries(props).filter(([k]) => !skip.includes(k)).map(([k, raw]) => {
        const s = base(raw)
        const check = checks.find((c) => c.code === FIELD_CHECK[k])
        const bad = check && !check.ok
        const v = params[k] ?? s.default ?? ''
        const limits = [s.minimum ?? s.exclusiveMinimum, s.maximum ?? s.exclusiveMaximum]
        const hint = bad ? say(check!)
          : check ? `${t('한도', 'limit')} ${check.limit} ${unit(check.unit)}`.trim()
          : limits[1] !== undefined ? `${limits[0] ?? ''}–${limits[1]} ${UNIT[k] ?? ''}` : (s.description ?? '')
        return (
          <label key={k} className="field">
            <span>{PARAM[k] ?? s.title ?? k} {UNIT[k] && <span className="muted small">({UNIT[k]})</span>}</span>
            {s.type === 'boolean' ? (
              <input type="checkbox" checked={!!v} style={{ alignSelf: 'flex-start' }} onChange={(e) => onChange({ ...params, [k]: e.target.checked })} />
            ) : s.type === 'array' ? (
              <input className={bad ? 'bad' : ''} value={Array.isArray(v) ? v.join(', ') : String(v)} placeholder="26, 28, 35"
                     onChange={(e) => onChange({ ...params, [k]: e.target.value.split(/[\s,]+/).filter(Boolean).map(Number).filter((x) => Number.isInteger(x)) })} />
            ) : s.enum ? (
              <select value={String(v)} onChange={(e) => onChange({ ...params, [k]: e.target.value })}>
                {s.enum.map((o) => <option key={String(o)}>{String(o)}</option>)}
              </select>
            ) : (
              <input type="number" className={bad ? 'bad' : ''} value={v === null ? '' : String(v)}
                     step={s.type === 'integer' ? 1 : 'any'}
                     onChange={(e) => onChange({ ...params, [k]: e.target.value === '' ? undefined
                       : s.type === 'integer' ? parseInt(e.target.value, 10) : parseFloat(e.target.value) })} />
            )}
            <span className={`hint ${bad ? 'bad' : ''}`}>{hint}</span>
          </label>
        )
      })}
    </div>
  )
}
