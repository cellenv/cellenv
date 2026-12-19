/** 8x8 per-channel values; stimulated channels are outlined. */
export function Heatmap({ values, stim = [], label }: { values: number[]; stim?: number[]; label: string }) {
  const max = Math.max(...values, 1e-9)
  return (
    <div className="heat" role="img" aria-label={label}>
      {values.map((v, i) => {
        const t = v / max
        const bg = `rgb(${Math.round(238 - t * 191)},${Math.round(236 - t * 157)},${Math.round(230 - t * 62)})`
        return <div key={i} className={stim.includes(i) ? 'stim' : ''} style={{ background: bg, color: t > 0.5 ? '#fff' : '#3B4456' }}
                    title={`채널 ${i}: ${v.toFixed(2)}`}>{i}</div>
      })}
    </div>
  )
}
