// Console language. Korean and English; chosen once per page load (switching reloads the page).
//   ?lang=en in the URL, then localStorage "cellenv.lang", then the browser language. Default English.
import * as en from './en'
import * as ko from './ko'

export type Lang = 'ko' | 'en'
const KEY = 'cellenv.lang'

function detect(): Lang {
  try {
    const q = new URLSearchParams(window.location.search).get('lang')
    if (q === 'ko' || q === 'en') { localStorage.setItem(KEY, q); return q }
    const saved = localStorage.getItem(KEY)
    if (saved === 'ko' || saved === 'en') return saved
    return navigator.language?.toLowerCase().startsWith('ko') ? 'ko' : 'en'
  } catch {
    return 'en'
  }
}

export const LANG: Lang = typeof window === 'undefined' ? 'en' : detect()
if (typeof document !== 'undefined') document.documentElement.lang = LANG

export function setLang(l: Lang) {
  localStorage.setItem(KEY, l)
  window.location.reload()
}

/** Inline text: t('한국어', 'English'). */
export const t = (koText: string, enText: string) => (LANG === 'ko' ? koText : enText)

const D = LANG === 'ko' ? ko : en
export const { CHECK_LABEL, REASON, STATE, STAGE, ROLE, LAYER, ITEM, VALIDATION_ITEM, VERDICT, TEMPLATE_TITLE, TEMPLATE_ABOUT, PARAM, PARAM_ABOUT, CHOICE } = D
/** What a template is called on screen; one this console does not know keeps its id. */
export const templateName = (id: string) => TEMPLATE_TITLE[id] ?? id
export const reason = (code: string | null | undefined) => (code ? REASON[code] ?? { text: code, fix: '' } : null)
/** What to show an operator for a failed request.
 *
 * The server answers in English on purpose: its `message` is what goes into the audit log and into a
 * researcher's own notes. On screen the code decides the words, in the operator's language and with what
 * to do about it; a code this console does not know keeps the server's sentence rather than showing
 * nothing. The server's own words follow in `detail`, for a bug report. */
export const problem = (e: unknown): string => {
  const { text, fix, detail, wide } = said(e)
  // A wide code -- a plain 409, a plain 400, or one the server says more about than the code does -- keeps
  // the server's own sentence beside the words: "that cannot be done in the current state" on its own does
  // not tell an operator that the name is already taken, or that the loop would run late.
  const parts = [text, wide && detail && detail !== text ? `(${detail})` : '', fix]
  return parts.filter(Boolean).join(' ')
}
export const said = (e: unknown): { text: string; fix: string; detail: string; wide?: boolean } => {
  const message = e instanceof Error ? e.message : String(e ?? '')
  const code = (e as { detail?: { code?: string } } | null)?.detail?.code
  const known = code ? REASON[code] : undefined
  return known ? { ...known, detail: message } : { text: message, fix: '', detail: '' }
}
export const LOCALE = LANG === 'ko' ? 'ko-KR' : 'en-US'
