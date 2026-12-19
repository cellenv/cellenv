import type { Stack } from '../../api/types'
import { ITEM } from '../../i18n/ko'
import { useLayerName } from '../../app/text'
import { num } from '../../app/format'

/** Every limit per layer, the value in force and which layer set it (strictest wins). */
export function PolicyStackView({ stack }: { stack: Stack }) {
  const kinds = stack.layers.map((l) => l.kind)
  const ln = useLayerName()
  return (
    <table>
      <thead>
        <tr><th>항목</th>{stack.layers.map((l) => <th key={l.kind + l.name}>{ln(l.kind)}<div className="small muted" style={{ fontWeight: 400 }}>{l.name}</div></th>)}
          <th>적용 값</th><th>출처</th></tr>
      </thead>
      <tbody>
        {stack.rows.map((r) => (
          <tr key={r.item}>
            <td>{ITEM[r.item] ?? r.item} <span className="muted small">{r.unit}</span></td>
            {r.layers.map((v, i) => <td key={i} className={`layer-cell ${r.source.includes(kinds[i]) ? 'src' : ''}`}>{v === null ? <span className="muted">—</span> : num(v)}</td>)}
            <td><b>{num(r.effective)}</b></td>
            <td className="small">{r.source.map(ln).join(', ')}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
