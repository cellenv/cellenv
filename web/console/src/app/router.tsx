import { createBrowserRouter } from 'react-router'
import { Layout } from './Layout'
import { Audit } from '../pages/Audit'
import { Catalog } from '../pages/Catalog'
import { Compose } from '../pages/Compose'
import { Dashboard } from '../pages/Dashboard'
import { JobDetail } from '../pages/JobDetail'
import { Jobs } from '../pages/Jobs'
import { Lab } from '../pages/Lab'
import { Policy } from '../pages/Policy'
import { Results } from '../pages/Results'
import { Share } from '../pages/Share'
import { Studies } from '../pages/Studies'
import { Terms } from '../pages/Terms'

export const router = createBrowserRouter([
  {
    path: '/', element: <Layout />, children: [
      { index: true, element: <Dashboard /> },
      { path: 'catalog', element: <Catalog /> },
      { path: 'compose', element: <Compose /> },
      { path: 'jobs', element: <Jobs /> },
      { path: 'jobs/:id', element: <JobDetail /> },
      { path: 'jobs/:id/results', element: <Results /> },
      { path: 'jobs/:id/share', element: <Share /> },
      { path: 'studies', element: <Studies /> },
      { path: 'policy', element: <Policy /> },
      { path: 'audit', element: <Audit /> },
      { path: 'ontology', element: <Terms /> },
      { path: 'lab', element: <Lab /> },
    ],
  },
])
