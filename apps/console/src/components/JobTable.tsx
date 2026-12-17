import { Link } from 'react-router'
import type { Job } from '../api/types'
import { StateBadge } from './StateBadge'

export function JobTable({ jobs }: { jobs: Job[] }) {
  if (!jobs.length) return <p className="muted">아직 작업이 없습니다. <Link to="/compose">새 실험 작성</Link></p>
  return (
    <table>
      <thead><tr><th>작업</th><th>템플릿</th><th>상태</th><th>사유</th></tr></thead>
      <tbody>
        {jobs.map(j => (
          <tr key={j.id}>
            <td><Link to={`/jobs/${j.id}`}>{j.id}</Link></td>
            <td>{j.template}</td>
            <td><StateBadge state={j.state} /></td>
            <td className="muted">{j.error ?? ''}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
