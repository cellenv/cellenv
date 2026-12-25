import { createContext, useContext } from 'react'
import { LAYER, t } from '../i18n'

/** Words that differ when these screens are embedded elsewhere (the hosted product reuses them). */
export interface ConsoleText { projectLabel: string; projectNone: string; projectHint: string; layers?: Record<string, string> }
export const DEFAULT_TEXT: ConsoleText = {
  projectLabel: t('프로젝트 정책', 'Project policy'), projectNone: t('없음 (연구실 정책만)', 'None (lab policy only)'), projectHint: t('프로젝트 정책은 연구실 정책 위에 겹쳐 적용됩니다.', 'A project policy is stacked on top of the lab policy.'),
}
export const TextCtx = createContext<ConsoleText>(DEFAULT_TEXT)
export const useText = () => useContext(TextCtx)

/** A layer's own name without the words its kind already says: "Lab 2026-12" is shown after "Lab". */
export const layerDetail = (name: string) => name.replace(/^Lab /, '').replace(/ defaults$/, t(' 기본값', ' defaults'))

/** Name of a policy layer (device, lab, project, ...), with the embedding app's renames. */
export function useLayerName() {
  const t = useText()
  return (k: string) => t.layers?.[k] ?? LAYER[k] ?? k
}
