/** The five stages of an experiment, and which one a run is on.
 *
 * Which stage a screen shows comes from the run's own state, not from where somebody clicked, so a reload
 * shows the same stage and two screens of one run never disagree. Before a run exists there is only the
 * first stage; once it does, the state the server gave decides. A run that was refused is back at the
 * safety check, because that is where the answer is, and a run that ended -- however it ended -- is at
 * the result, because that is where what is left of it can be read.
 */
export type Stage = 'compose' | 'check' | 'queued' | 'running' | 'result'

export const STAGES: Stage[] = ['compose', 'check', 'queued', 'running', 'result']

/** The stage a run is on, by the state the server gave it. */
export function stageOf(job: { state?: string } | null | undefined): Stage {
  switch (job?.state) {
    case undefined: return 'compose'
    case 'QUEUED': return 'queued'
    case 'ASSIGNED': case 'RUNNING': return 'running'
    case 'REJECTED': return 'check'
    default: return 'result'
  }
}

/** How far along a run is, as a fraction, for a progress bar that does not pretend to know the time. */
export function through(at: Stage): number {
  return (STAGES.indexOf(at) + 1) / STAGES.length
}
