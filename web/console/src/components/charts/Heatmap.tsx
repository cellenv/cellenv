import { t } from '../../i18n'
/** 8x8 per-channel values; stimulated channels are outlined. */
export function Heatmap({ values, stim = [], label }: { values: number[]; stim?: number[]; label: string }) {
  const max = Math.max(...values, 1e-9)
  return (
    <div className="heat" role="img" aria-label={label}>
      {values.map((v, i) => {
        const k = v / max
        const bg = `rgb(${Math.round(238 - k * 191)},${Math.round(236 - k * 157)},${Math.round(230 - k * 62)})`
        return <div key={i} className={stim.includes(i) ? 'stim' : ''} style={{ background: bg, color: k > 0.5 ? '#fff' : '#3B4456' }}
                    title={`${t('채널', 'Channel')} ${i}: ${v.toFixed(2)}`}>{i}</div>
      })}
    </div>
  )
}
