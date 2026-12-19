import { useRef } from 'react'
import { t } from '../../i18n'

/** 8x8 electrode map. Blocked channels are disabled; arrow keys move focus, space toggles. */
export function ChannelGrid({ selected, blocked, onChange, count = 64, max }: {
  selected: number[]; blocked: number[]; onChange: (v: number[]) => void; count?: number; max?: number
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const toggle = (i: number) => {
    if (selected.includes(i)) onChange(selected.filter((x) => x !== i))
    else if (!max || selected.length < max) onChange([...selected, i].sort((a, b) => a - b))
  }
  const move = (i: number, e: React.KeyboardEvent) => {
    const d = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 8, ArrowUp: -8 }[e.key]
    if (d === undefined) return
    e.preventDefault()
    refs.current[Math.min(count - 1, Math.max(0, i + d))]?.focus()
  }
  return (
    <div className="chgrid" role="group" aria-label={t('자극 채널 선택', 'Select stimulation channels')}>
      {Array.from({ length: count }, (_, i) => {
        const lk = blocked.includes(i), on = selected.includes(i)
        return (
          <button key={i} ref={(el) => { refs.current[i] = el }} type="button" disabled={lk && !on}
                  style={lk && on ? { background: 'var(--warn)', borderColor: 'var(--warn)' } : undefined}
                  aria-pressed={selected.includes(i)} aria-label={`${t('채널', 'Channel')} ${i}${lk ? ` (${t('정책상 금지', 'blocked by policy')})` : ''}`}
                  onClick={() => toggle(i)} onKeyDown={(e) => move(i, e)}>{i}</button>
        )
      })}
    </div>
  )
}
