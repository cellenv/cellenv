import type { Check, ParamSchema, TemplateInfo } from '../../api/types'
import { CHOICE, PARAM, PARAM_ABOUT, t } from '../../i18n'
import { num, PARAM_UNIT as UNIT, unit } from '../../app/format'
import { say } from '../safety/DecisionChip'

const FIELD_CHECK: Record<string, string> = { amplitude_ua: 'AMPLITUDE', width_us: 'WIDTH', iti_s: 'RATE', trials: 'RUN_BUDGET' }

function base(s: ParamSchema): ParamSchema {
  return s.anyOf?.find((x) => x.type !== 'null') ?? s
}

/** Fields generated from the template's JSON schema. Channel lists and input matrices are edited elsewhere. */
export function ParamForm({ tpl, params, onChange, checks, skip, fixed = [], byArm = [], allFixed = false }: {
  tpl: TemplateInfo; params: Record<string, unknown>; onChange: (p: Record<string, unknown>) => void
  checks: Check[]; skip: string[]
  /** Values a study registered. They are shown, because they are part of what the run is, and they cannot
   *  be typed over: a run that departs from them is refused, and a field that accepts an edit and then
   *  loses it at the gateway is a field that lied. */
  fixed?: string[]
  /** Values the arm brings. The server assigns the arm, so what is shown here is the template's own value
   *  and not what the run will use: the field says who decides it rather than showing a number that is
   *  about to be replaced. */
  byArm?: string[]
  /** A run under a study. What the study did not register is not the operator's to set either: the server
   *  refuses any value that departs from the registration, and a parameter it left out has no registered
   *  value for a submitted one to agree with. So every field is shown and none of them is typed over. */
  allFixed?: boolean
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
          : check ? `${t('한도', 'limit')} ${num(check.limit)} ${unit(check.unit)}`.trim()
          : limits[1] !== undefined ? `${limits[0] ?? ''}–${num(limits[1])} ${UNIT[k] ?? ''}`.trim() : PARAM_ABOUT[k] ?? s.description ?? raw.description ?? ''
        const arm = byArm.includes(k)
        const lock = fixed.includes(k) || arm || allFixed
        const who = arm ? t('군이 정함', 'set by the arm')
          : fixed.includes(k) ? t('연구가 고정', 'fixed by the study')
          : t('템플릿이 정함', "the template's own value")
        return (
          <label key={k} className="field">
            <span>{PARAM[k] ?? s.title ?? k} {UNIT[k] && <span className="muted small">({UNIT[k]})</span>}
              {lock && <span className="muted small"> · {who}</span>}</span>
            {s.type === 'boolean' ? (
              <input type="checkbox" disabled={lock} checked={!!v} style={{ alignSelf: 'flex-start' }} onChange={(e) => onChange({ ...params, [k]: e.target.checked })} />
            ) : s.type === 'array' ? (
              <input className={bad ? 'bad' : ''} disabled={lock} value={Array.isArray(v) ? v.join(', ') : String(v)} placeholder="26, 28, 35"
                     onChange={(e) => onChange({ ...params, [k]: e.target.value.split(/[\s,]+/).filter(Boolean).map(Number).filter((x) => Number.isInteger(x)) })} />
            ) : s.enum ? (
              <select disabled={lock} value={String(v)} onChange={(e) => onChange({ ...params, [k]: e.target.value })}>
                {s.enum.map((o) => <option key={String(o)} value={String(o)}>{CHOICE[String(o)] ?? String(o)}</option>)}
              </select>
            ) : (
              <input type="number" disabled={lock} className={bad ? 'bad' : ''} value={v === null ? '' : String(v)}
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
