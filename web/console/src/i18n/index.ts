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
export const { CHECK_LABEL, REASON, STATE, STAGE, ROLE, LAYER, ITEM, TEMPLATE_TITLE, TEMPLATE_ABOUT, PARAM, PARAM_ABOUT, CHOICE } = D
/** What a template is called on screen; one this console does not know keeps its id. */
export const templateName = (id: string) => TEMPLATE_TITLE[id] ?? id
export const reason = (code: string | null | undefined) => (code ? REASON[code] ?? { text: code, fix: '' } : null)
export const LOCALE = LANG === 'ko' ? 'ko-KR' : 'en-US'
