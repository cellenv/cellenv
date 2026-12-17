import { createBrowserRouter } from 'react-router'
import { Layout } from './Layout'
import { Dashboard } from '../pages/Dashboard'
import { Compose } from '../pages/Compose'
import { Jobs } from '../pages/Jobs'
import { JobDetail } from '../pages/JobDetail'
import { Policy } from '../pages/Policy'
import { Audit } from '../pages/Audit'

// One route per screen in design/mockups (Results is folded into JobDetail for now).
export const router = createBrowserRouter([
  {
    path: '/', element: <Layout />, children: [
      { index: true, element: <Dashboard /> },
      { path: 'compose', element: <Compose /> },
      { path: 'jobs', element: <Jobs /> },
      { path: 'jobs/:id', element: <JobDetail /> },
      { path: 'policy', element: <Policy /> },
      { path: 'audit', element: <Audit /> },
    ],
  },
])
