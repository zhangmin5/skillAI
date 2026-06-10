import { Suspense, lazy, useEffect } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { Spin } from 'antd'
import { LoadingOutlined } from '@ant-design/icons'
import MainLayout from './components/Layout/MainLayout'
import ErrorBoundary from './components/Common/ErrorBoundary'
import LoginPage from './pages/Login'
import { useAuthStore } from './stores/authStore'

// Lazy-load pages for code splitting
const Dashboard = lazy(() => import('./pages/Dashboard'))
const SkillList = lazy(() => import('./pages/Skills/SkillList'))
const WorkflowList = lazy(() => import('./pages/Workflows/WorkflowList'))
const WorkflowEditor = lazy(() => import('./pages/Workflows/WorkflowEditor'))
const WorkflowRuns = lazy(() => import('./pages/Workflows/WorkflowRuns'))
const AgentList = lazy(() => import('./pages/Agents/AgentList'))
const AgentChat = lazy(() => import('./pages/Agents/AgentChat'))
const ModelList = lazy(() => import('./pages/Models/ModelList'))
const MonitorPage = lazy(() => import('./pages/Monitor/MonitorPage'))
const ExecutionDetail = lazy(() => import('./pages/Executions/ExecutionDetail'))
const SettingsPage = lazy(() => import('./pages/Settings'))

const LoadingFallback = () => (
  <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
    <Spin indicator={<LoadingOutlined style={{ fontSize: 32 }} spin />} />
  </div>
)

// Auth guard — uses authStore (which validates token expiry during hydrate)
function RequireAuth({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuthStore()
  const location = useLocation()

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }
  return <>{children}</>
}

export default function App() {
  const hydrate = useAuthStore((s) => s.hydrate)

  // Hydrate auth state on first mount (restores token + user from JWT)
  useEffect(() => {
    hydrate()
  }, [hydrate])

  return (
    <ErrorBoundary>
      <Suspense fallback={<LoadingFallback />}>
        <Routes>
          {/* Public routes */}
          <Route path="/login" element={<LoginPage />} />

          {/* Protected routes — wrapped in MainLayout sidebar */}
          <Route
            element={
              <RequireAuth>
                <MainLayout />
              </RequireAuth>
            }
          >
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/skills" element={<SkillList />} />
            <Route path="/workflows" element={<WorkflowList />} />
            <Route path="/workflows/:id/edit" element={<WorkflowEditor />} />
            <Route path="/workflows/:id/runs" element={<WorkflowRuns />} />
            <Route path="/agents" element={<AgentList />} />
            <Route path="/agents/:id/chat" element={<AgentChat />} />
            <Route path="/models" element={<ModelList />} />
            <Route path="/monitor" element={<MonitorPage />} />
            <Route path="/executions/:id" element={<ExecutionDetail />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>

          {/* Default redirect */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  )
}
