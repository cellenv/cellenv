import type { RoomId } from '../../app/rooms'

const DRAWN: Record<RoomId, React.ReactNode> = {
  study: <>
    <path d="M36 18C28 11 17 10 8 12V56C17 54 28 55 36 62C44 55 55 54 64 56V12C55 10 44 11 36 18Z" />
    <path d="M36 18V62M16 23C20 22.5 24 23 28 25M16 33C20 32.5 24 33 28 35M44 25C48 23 52 22.5 56 23" />
    <path d="M44 35C48 33 52 32.5 56 33" className="lit" />
  </>,
  prep: <>
    <rect x="9" y="9" width="54" height="54" rx="8" />
    {[0, 1, 2, 3].flatMap((r) => [0, 1, 2, 3].map((c) => (
      <circle key={`${r}${c}`} cx={19.5 + 11 * c} cy={19.5 + 11 * r} r="3.2" className={(r === 1 || r === 2) && (c === 1 || c === 2) ? 'lit full' : undefined} />)))}
    <path d="M19 9V4M30.5 9V4M41.5 9V4M53 9V4M19 68V63M30.5 68V63M41.5 68V63M53 68V63" />
  </>,
  gate: <>
    <path d="M10 66V8H62V66M4 66H68" />
    <path d="M20 66V18H52V66" />
    <path d="M20 49H52" className="lit" strokeWidth="4" />
    <path d="M26 41C30 26 33 26 36 41S42 56 46 41" className="lit" />
  </>,
  inc: <>
    <circle cx="36" cy="36" r="29" />
    <circle cx="36" cy="36" r="22.5" />
    <path d="M36 7A29 29 0 0 1 62.2 23.5" className="lit" strokeWidth="5" />
    <path d="M30 38L22 30M30 38L23 47M30 38L43 33M43 33L50 25M43 33L51 42" />
    <circle cx="30" cy="38" r="4.5" className="lit full" />
    <circle cx="43" cy="33" r="3.5" className="lit full" />
  </>,
  rec: <>
    <path d="M5 64H67M5 8H67M9 8V64M63 8V64" />
    <path d="M16 64V28H24V64M24 64V20H32V64M32 64V33H40V64" />
    <path d="M40 64V24H48V64Z" className="lit full" />
    <path d="M50 62L56 34" />
  </>,
}

/** What stands in a room, as a line drawing. The name is always beside it, so it is not read out. */
export function RoomIcon({ id }: { id: RoomId }) {
  return <svg className="room-icon" viewBox="0 0 72 72" aria-hidden="true"><g>{DRAWN[id]}</g></svg>
}
