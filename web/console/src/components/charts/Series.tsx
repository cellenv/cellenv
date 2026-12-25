import { t } from '../../i18n'
/** Simple line chart for per-trial values, with an optional previous run in grey. */
export function Series({ a, b, height = 140, label, bare }: { a: number[]; b?: number[]; height?: number; label: string; bare?: boolean }) {
  const all = [...a, ...(b ?? [])]
  if (!all.length) return <div className="muted small">{t('데이터 없음', 'No data')}</div>
  const max = Math.max(...all, 1), n = Math.max(a.length, b?.length ?? 0), w = 560
  const pts = (s: number[]) => s.map((v, i) => `${(i / Math.max(n - 1, 1)) * (w - 20) + 10},${height - 10 - (v / max) * (height - 30)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" role="img" aria-label={label}>
      <line x1="10" x2={w - 10} y1={height - 10} y2={height - 10} stroke="#E3E1DA" />
      {b && b.length > 0 && <polyline points={pts(b)} fill="none" stroke="#C9C6BC" strokeWidth="2" />}
      <polyline points={pts(a)} fill="none" stroke="#2F6FDB" strokeWidth="2" />
      {!bare && <text x="10" y="14" fontSize="13" fill="#5B6473">{t('최대', 'max')} {max}</text>}
    </svg>
  )
}

export function Bars({ values, highlight = [], height = 90 }: { values: number[]; highlight?: number[]; height?: number }) {
  const max = Math.max(...values, 1), w = 560, bw = w / Math.max(values.length, 1)
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" role="img" aria-label={t('채널별 값', 'Values per channel')}>
      {values.map((v, i) => (
        <rect key={i} x={i * bw + 1} width={Math.max(bw - 2, 1)} y={height - (v / max) * (height - 4)} height={(v / max) * (height - 4)}
              fill={highlight.includes(i) ? '#C2410C' : '#2F6FDB'} opacity={0.85} />
      ))}
    </svg>
  )
}
