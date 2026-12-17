import { api } from '../api/client'
import { useApi } from '../api/useApi'
import { JobTable } from '../components/JobTable'

export function Jobs() {
  const { data } = useApi(api.jobs, [], 2000)
  return <><header className="head"><h1>작업</h1></header><section className="card"><JobTable jobs={data ?? []} /></section></>
}
