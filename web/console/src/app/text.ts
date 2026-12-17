import { createContext, useContext } from 'react'
import { LAYER } from '../i18n/ko'

/** Words that differ when these screens are embedded elsewhere (the hosted product reuses them). */
export interface ConsoleText { projectLabel: string; projectNone: string; projectHint: string; layers?: Record<string, string> }
export const DEFAULT_TEXT: ConsoleText = {
  projectLabel: '프로젝트 정책', projectNone: '없음 (연구실 정책만)', projectHint: '프로젝트 정책은 연구실 정책 위에 겹쳐 적용됩니다.',
}
export const TextCtx = createContext<ConsoleText>(DEFAULT_TEXT)
export const useText = () => useContext(TextCtx)

/** Name of a policy layer (device, lab, project, ...), with the embedding app's renames. */
export function useLayerName() {
  const t = useText()
  return (k: string) => t.layers?.[k] ?? LAYER[k] ?? k
}
