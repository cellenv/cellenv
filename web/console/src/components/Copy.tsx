import { useState } from 'react'
import { t } from '../i18n'

export function Copy({ text, label = t('복사', 'Copy') }: { text: string; label?: string }) {
  const [done, setDone] = useState<boolean | null>(null)
  return <button type="button" className="btn sm ghost" onClick={() => {
    // The clipboard is missing on plain http from another machine, which is how a lab often opens this.
    (navigator.clipboard?.writeText(text) ?? Promise.reject()).then(() => setDone(true), () => setDone(false))
  }}>{done === null ? label : done ? t('복사됨', 'Copied') : t('복사할 수 없습니다. 텍스트를 직접 선택하세요', 'Cannot copy here. Select the text')}</button>
}
