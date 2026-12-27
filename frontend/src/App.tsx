import { lazy as lazyPage, Suspense as PageSuspense } from 'react'
const Documentation = lazyPage(() => import('./pages/Documentation'))
const RefundAgent = lazyPage(() => import('./pages/RefundAgent'))
const Prompts = lazyPage(() => import('./pages/Prompts'))
const Gateway = lazyPage(() => import('./pages/Gateway'))
import { useEffect, useState } from 'react'

import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from 'react-router-dom'

import Layout from './components/Layout'
import Login from './pages/Login'
const Overview = lazyPage(() => import('./pages/Overview'))
const Traces = lazyPage(() => import('./pages/Traces'))
const Playground = lazyPage(() => import('./pages/Playground'))

import { TOKEN_KEY } from './lib/api'

export default function App() {
  const [authenticated, setAuthenticated] = useState(
    Boolean(sessionStorage.getItem(TOKEN_KEY)),
  )

  function logout() {
    sessionStorage.removeItem(TOKEN_KEY)
    setAuthenticated(false)
  }

  useEffect(() => {
    window.addEventListener('tomato-expired', logout)

    return () => {
      window.removeEventListener('tomato-expired', logout)
    }
  }, [])

  if (!authenticated) {
    return <Login onLogin={() => setAuthenticated(true)} />
  }

  return (
    <BrowserRouter>
      <PageSuspense fallback={<div style={{padding: 24}}>Loading page...</div>}>
<Routes>
        <Route element={<Layout logout={logout} />}>
          <Route index element={<Overview />} />
          <Route path="/traces" element={<Traces />} />
          <Route path="/playground" element={<Playground />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      <Route path="/gateway" element={<Gateway />} />
        <Route path="/prompts" element={<Prompts />} />
        <Route path="/agent" element={<RefundAgent />} />
        <Route path="/documentation" element={<Documentation />} />
        </Routes>
</PageSuspense>
    </BrowserRouter>
  )
}