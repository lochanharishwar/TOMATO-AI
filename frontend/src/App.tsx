import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import Login from './pages/Login'
import { Loading } from './components/ui'
import { TOKEN_KEY } from './lib/api'

const Overview = lazy(() => import('./pages/Overview'))
const Gateway = lazy(() => import('./pages/Gateway'))
const Prompts = lazy(() => import('./pages/Prompts'))
const Traces = lazy(() => import('./pages/Traces'))
const RefundAgent = lazy(() => import('./pages/RefundAgent'))
const Playground = lazy(() => import('./pages/Playground'))
const Documentation = lazy(() => import('./pages/Documentation'))

export default function App() {
  const [authenticated, setAuthenticated] = useState(
    Boolean(sessionStorage.getItem(TOKEN_KEY)),
  )

  const [loginOpen, setLoginOpen] = useState(false)

  function logout() {
    sessionStorage.removeItem(TOKEN_KEY)
    window.history.replaceState(null, '', window.location.pathname)
    setAuthenticated(false)
    setLoginOpen(false)
  }

  useEffect(() => {
    const requestLive = () => setLoginOpen(true)
    window.addEventListener('tomato-expired', logout)
    window.addEventListener('tomato-live-request', requestLive)

    return () => {
      window.removeEventListener('tomato-expired', logout)
      window.removeEventListener('tomato-live-request', requestLive)
    }
  }, [])

  return (
    <>
    <BrowserRouter key={authenticated ? 'live' : 'demo'}>
      <Routes>
        <Route element={<Layout
          logout={logout}
          live={authenticated}
          onLive={() => setLoginOpen(true)}
        />}>
          <Route index element={<Suspense fallback={<Loading />}><Overview /></Suspense>} />
          <Route path="/gateway" element={<Suspense fallback={<Loading />}><Gateway /></Suspense>} />
          <Route path="/prompts" element={<Suspense fallback={<Loading />}><Prompts /></Suspense>} />
          <Route path="/traces" element={<Suspense fallback={<Loading />}><Traces /></Suspense>} />
          <Route path="/agent" element={<Suspense fallback={<Loading />}><RefundAgent /></Suspense>} />
          <Route path="/playground" element={<Suspense fallback={<Loading />}><Playground /></Suspense>} />
          <Route path="/documentation" element={<Suspense fallback={<Loading />}><Documentation /></Suspense>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>

    {loginOpen && !authenticated && (
      <Login
        onLogin={() => {
          window.history.replaceState(null, '', window.location.pathname)
          setAuthenticated(true)
          setLoginOpen(false)
        }}
        onCancel={() => setLoginOpen(false)}
      />
    )}
    </>
  )
}
