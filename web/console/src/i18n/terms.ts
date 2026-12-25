// Korean for the vocabulary, whose own text (cellenv/terms.json) is English. tests/ui/terms.test.mjs fails when a
// concept, a relation or a named cell type has none.
export const CONCEPT_KO: Record<string, [name: string, meaning: string]> = {
  run: ['실행', '템플릿을 배양체 하나에서 한 번 실행한 것입니다. 결과 파일의 내용은 모두 실행 하나에 대한 것입니다.'],
  culture: ['배양체', '접시 하나에서 살아 있는 세포입니다. 시뮬레이터 실행에서는 가상의 배양체이고, 실제 세포는 쓰지 않습니다.'],
  species: ['종', '세포가 어느 생물에서 왔는지 연구실이 적은 것입니다.'],
  cell_line: ['세포주', '배양체를 키워 낸 세포주로, 연구실이 적은 것입니다. 연구실에서 만든 세포주에는 공개 식별자가 없습니다.'],
  cell_type: ['세포 종류', '어떤 세포인지 연구실이 적은 것입니다.'],
  health: ['건강 점수', '배양체의 상태를 0에서 1 사이로 나타낸 점수입니다. 점수가 낮아지면 정책이 한도를 줄일 수 있습니다.'],
  template: ['템플릿', '실행이 따른 실험 절차이며 버전이 있습니다. 같은 템플릿과 값으로 다시 실행할 수 있습니다.'],
  device: ['장비', '자극을 주고 신호를 기록한 것으로, 실제 장비이거나 시뮬레이터입니다.'],
  policy: ['안전 정책', '실행에 적용된 수치 한도입니다. 연구실, 장비, 템플릿의 한도를 모두 만족하는 범위입니다.'],
  request: ['요청한 펄스', '템플릿이 주려고 한 자극 펄스입니다. 안전 검사가 하나씩 허용하거나 거부합니다.'],
  admitted: ['허용한 펄스', '안전 검사가 허용한 펄스입니다. 실제로 전달됐는지와 관계없이 두 위상의 전하를 모두 예산에서 뺍니다.'],
  denied: ['거부한 펄스', '안전 검사가 막은 자극 요청입니다. 장비까지 가지 않았습니다.'],
  delivered: ['전달한 펄스', '허용한 펄스 가운데 장비 소프트웨어가 전달했다고 보고한 것입니다.'],
  failed: ['실패한 펄스', '허용했지만 장비에서 오류가 난 펄스입니다. 일부 또는 전부가 전달됐을 수도 있습니다.'],
  unconfirmed: ['확인되지 않은 펄스', '허용했지만 도중에 프로그램이 멈춰 장비의 보고를 받지 못한 펄스입니다.'],
  charge: ['전하', '펄스 하나가 옮기는 전하입니다. 두 위상과 모든 채널을 더하며, 2 × 진폭 × 폭 × 채널 수로 계산합니다.'],
}
/** Read as "[from] → [to]: this". */
export const RELATION_KO: Record<string, string> = {
  'run>culture': '대상', 'run>template': '따른 절차', 'run>device': '수행한 장비', 'run>policy': '적용한 한도', 'run>request': '요청',
  'culture>species': '유래한 종', 'culture>cell_line': '키워 낸 세포주', 'culture>cell_type': '들어 있는 세포', 'culture>health': '매긴 점수', 'health>policy': '한도 축소',
  'policy>request': '허용 여부', 'admitted>charge': '합계',
}
export const TERM_KO: Record<string, string> = {
  'NCBITaxon:9606': '사람', 'NCBITaxon:10090': '생쥐', 'NCBITaxon:10116': '쥐(랫드)',
  'CL:0002319': '신경계 세포', 'CL:0000047': '신경 줄기세포', 'CL:0000540': '뉴런', 'CL:0000679': '글루탐산성 뉴런', 'CL:0000617': 'GABA성 뉴런',
  'CL:0000700': '도파민성 뉴런', 'CL:0000108': '콜린성 뉴런', 'CL:0000850': '세로토닌성 뉴런', 'CL:0000100': '운동 뉴런', 'CL:0000101': '감각 뉴런',
  'CL:0000598': '피라미드 뉴런', 'CL:0010012': '대뇌 피질 뉴런', 'CL:0008031': '피질 사이뉴런', 'CL:0002608': '해마 뉴런',
  'CL:0000125': '아교세포', 'CL:0000127': '별아교세포', 'CL:0000128': '희소돌기아교세포', 'CL:0000129': '미세아교세포',
}
