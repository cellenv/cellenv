/** The console as a floor plan: which room a screen is in, and how far an experiment has come through them.
 *
 *  An experiment is registered in the library, set up in the prep room, checked at the gate, waits, runs in
 *  the incubator and is kept in the archive. That order is the only thing this file knows; the words are in
 *  the components, so that it can be tested without a browser.
 */
export type RoomId = 'study' | 'prep' | 'gate' | 'inc' | 'rec'
export type StationId = RoomId | 'queue'

/** In the order an experiment passes them, the queue between the gate and the incubator. */
export const STATIONS: StationId[] = ['study', 'prep', 'gate', 'queue', 'inc', 'rec']
export const ROOMS: { id: RoomId; n: number; paths: string[] }[] = [
  { id: 'study', n: 1, paths: ['/studies', '/ontology'] },
  { id: 'prep', n: 2, paths: ['/compose', '/catalog'] },
  { id: 'gate', n: 3, paths: ['/policy'] },
  { id: 'inc', n: 4, paths: ['/lab'] },
  { id: 'rec', n: 5, paths: ['/jobs', '/audit'] },
]

/** The room a screen is in; null on the floor plan itself. */
export function roomOf(pathname: string): RoomId | null {
  return ROOMS.find((r) => r.paths.some((p) => pathname === p || pathname.startsWith(`${p}/`)))?.id ?? null
}

interface JobLike { id: string; state: string; created_at: number; assigned_at: number | null; ended_at: number | null }
export type Stage = 'idle' | 'queued' | 'assigned' | 'running' | 'refused' | 'refused-device' | 'stopped' | 'failed' | 'done'
export interface Position<J> { stage: Stage; at: StationId | null; job: J | null }

const FRESH_S = 600                    // how long an ended run stays the headline

/** Where the experiment to talk about is. A run on a device comes before one that waits, and either before one
 *  that ended: an ended run is the headline for ten minutes and then the plan goes back to being at rest. */
export function position<J extends JobLike>(o: { running: J[]; recent: J[]; counts: Partial<Record<string, number>> }, now: number): Position<J> {
  if (o.running[0]) return { stage: 'running', at: 'inc', job: o.running[0] }
  // `recent` is the newest eight, so a run that has waited behind many others may not be in it: the count
  // still says that one waits, and the headline then names no run.
  if (o.counts.ASSIGNED) return { stage: 'assigned', at: 'inc', job: o.recent.find((j) => j.state === 'ASSIGNED') ?? null }
  if (o.counts.QUEUED) return { stage: 'queued', at: 'queue', job: o.recent.find((j) => j.state === 'QUEUED') ?? null }
  const last = o.recent[0]
  if (!last || now - (last.ended_at ?? last.created_at) > FRESH_S) return { stage: 'idle', at: null, job: null }
  switch (last.state) {
    case 'REJECTED': return last.assigned_at ? { stage: 'refused-device', at: 'inc', job: last } : { stage: 'refused', at: 'gate', job: last }
    case 'CANCELLED': return { stage: 'stopped', at: last.assigned_at ? 'inc' : 'queue', job: last }
    case 'FAILED': return { stage: 'failed', at: 'inc', job: last }
    case 'COMPLETED': return { stage: 'done', at: 'rec', job: last }
    default: return { stage: 'idle', at: null, job: null }
  }
}
