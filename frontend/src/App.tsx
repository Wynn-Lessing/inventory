import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { Spin } from 'antd'
import AppShell from './components/AppShell'
import { FilterProvider } from './contexts/FiltersContext'
import LoginPage from './pages/LoginPage'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const DataSummary = lazy(() => import('./pages/DataSummary'))
const AnalysisPages = lazy(() => import('./pages/AnalysisPages'))
const DataUpload = lazy(() => import('./pages/DataUpload'))
const AdminPages = lazy(() => import('./pages/AdminPages'))

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => Boolean(localStorage.getItem('inventory-auth-token')))
  useEffect(() => {
    const expire = () => setAuthenticated(false)
    window.addEventListener('inventory-auth-expired', expire)
    return () => window.removeEventListener('inventory-auth-expired', expire)
  }, [])
  if (!authenticated) return <LoginPage onSuccess={() => setAuthenticated(true)} />

  function logout() {
    localStorage.removeItem('inventory-auth-token')
    localStorage.removeItem('inventory-auth-user')
    setAuthenticated(false)
  }

  return (
    <BrowserRouter>
      <FilterProvider>
        <AppShell onLogout={logout}>
          <Suspense fallback={<div className="page-loading"><Spin size="large" /></div>}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/summary" element={<DataSummary />} />
              <Route path="/outbound" element={<AnalysisPages page="outbound" />} />
              <Route path="/saleable" element={<AnalysisPages page="saleable" />} />
              <Route path="/turnover" element={<AnalysisPages page="turnover" />} />
              <Route path="/reorder" element={<AnalysisPages page="reorder" />} />
              <Route path="/uploads" element={<DataUpload />} />
              <Route path="/maintenance" element={<AdminPages page="maintenance" />} />
              <Route path="/audit" element={<AdminPages page="audit" />} />
              <Route path="/exports" element={<AdminPages page="exports" />} />
              <Route path="/parameters" element={<AdminPages page="parameters" />} />
            </Routes>
          </Suspense>
        </AppShell>
      </FilterProvider>
    </BrowserRouter>
  )
}
