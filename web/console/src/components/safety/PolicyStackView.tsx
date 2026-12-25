import type { Stack } from '../../api/types'
import { ITEM, t } from '../../i18n'
import { layerDetail, useLayerName } from '../../app/text'
import { num, unit } from '../../app/format'

/** Every limit per layer, the value in force and which layer set it (strictest wins). */
export function PolicyStackView({ stack }: { stack: Stack }) {
  const kinds = stack.layers.map((l) => l.kind)
  const ln = useLayerName()
  return (
    <div className="scroll"><table>
      <thead>
        <tr><th>{t('항목', 'Limit')}</th>{stack.layers.map((l) => <th key={l.kind + l.name}>{ln(l.kind)}<div className="small muted" style={{ fontWeight: 400 }}>{layerDetail(l.name)}</div></th>)}
          <th>{t('적용 값', 'In force')}</th><th>{t('기준', 'Set by')}</th></tr>
      </thead>
      <tbody>
        {stack.rows.map((r) => (
          <tr key={r.item}>
            <td>{ITEM[r.item] ?? r.item} {r.unit && <span className="muted small">({unit(r.unit)})</span>}</td>
            {r.layers.map((v, i) => <td key={i} className={`layer-cell ${r.source.includes(kinds[i]) ? 'src' : ''}`}>{v === null ? <span className="muted">—</span> : num(v)}</td>)}
            <td><b>{num(r.effective)}</b></td>
            <td className="small">{r.source.map(ln).join(', ')}</td>
          </tr>
        ))}
      </tbody>
    </table></div>
  )
}
