import type { Job } from '../../api/types'
import { CHECK_LABEL } from '../../i18n'

/** Which checks stopped a run, by name, with the server's own message kept beside them. */
export function Denied({ job }: { job: Job }) {
  const which = (job.policy?.denied ?? []).map((c) => CHECK_LABEL[c] ?? c)
  return <div className="small">{which.length > 0 && <b>{which.join(', ')} </b>}{job.error && <span className="mono">{job.error.replace(/^SAFETY_ENVELOPE: /, '')}</span>}</div>
}
