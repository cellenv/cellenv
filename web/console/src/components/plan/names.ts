import type { StationId } from '../../app/rooms'
import { t } from '../../i18n'

export const ROOM: Record<StationId, string> = {
  study: t('서재', 'Library'), prep: t('준비실', 'Prep room'), gate: t('안전 통로', 'Safety gate'),
  queue: t('대기열', 'Queue'), inc: t('배양실', 'Incubator'), rec: t('기록실', 'Archive'),
}
/** Every screen of the console, by the path it is at. */
export const SCREEN: Record<string, string> = {
  '/studies': t('연구', 'Studies'), '/ontology': t('온톨로지', 'Ontology'), '/compose': t('작업대', 'Workbench'), '/catalog': t('템플릿', 'Templates'),
  '/policy': t('안전 정책', 'Safety policy'), '/lab': t('배양체·장비', 'Cultures and devices'), '/jobs': t('실행 기록', 'Runs'), '/audit': t('감사 로그', 'Audit log'),
}
