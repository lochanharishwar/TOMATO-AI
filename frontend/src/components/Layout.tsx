import { useEffect, useRef, useState } from 'react'
import {
  Activity, BookOpen, Bot, Code2, ChevronRight, Home, Layers3,
  LogOut, Menu, Search, X, FlaskConical,
} from 'lucide-react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

const groups = [
  {
    name: 'Workspace',
    items: [
      { label: 'Overview', path: '/', icon: Home },
      { label: 'Gateway & Teams', path: '/gateway', icon: Layers3 },
      { label: 'Prompts & Evals', path: '/prompts', icon: FlaskConical },
      { label: 'Traces', path: '/traces', icon: Activity },
      { label: 'Refund Agent', path: '/agent', icon: Bot },
    ],
  },
  {
    name: 'Developers',
    items: [
      { label: 'API Playground', path: '/playground', icon: Code2 },
      { label: 'Documentation', path: '/documentation', icon: BookOpen },
    ],
  },
]

export function Brand() {
  return (
    <div className="brand">
      <div className="tomato-mark" aria-hidden="true"><i /><b /></div>
      <div className="brand-wordmark">
        <strong>tomato<span>.</span></strong>
        <small>AI platform</small>
      </div>
    </div>
  )
}

export default function Layout({
  logout, live, onLive,
}: {
  logout: () => void
  live: boolean
  onLive: () => void
}) {
  const navigate = useNavigate()
  const location = useLocation()
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState(false)
  const menuRef = useRef<HTMLButtonElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const page = groups.flatMap(group => group.items).find(item => item.path === location.pathname)
  const close = () => {
    setOpen(false)
    requestAnimationFrame(() => menuRef.current?.focus())
  }

  useEffect(() => {
    if (!open) return
    closeRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
        requestAnimationFrame(() => menuRef.current?.focus())
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  useEffect(() => {
    const media = window.matchMedia('(min-width: 901px)')
    const onChange = () => { if (media.matches) setOpen(false) }
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <button className={`nav-backdrop ${open ? 'is-open' : ''}`} aria-label="Close navigation"
        type="button" tabIndex={-1} onClick={close} />
      <aside id="workspace-nav" className={`sidebar ${open ? 'sidebar-open' : ''}`} aria-label="Workspace navigation">
        <Brand />
        <button ref={closeRef} type="button" className="mobile-close icon-button" onClick={close} aria-label="Close navigation"><X size={20} /></button>
        <div className="workspace-selector">
          <div className="workspace-current">
            <i className={live ? 'live-dot' : 'demo-dot'} />
            <div>
              <strong>{live ? 'Live workspace' : 'Demo workspace'}</strong>
              <small>{live ? 'Production' : 'Read-only sample data'}</small>
            </div>
          </div>

          <button
            className="workspace-switch"
            type="button"
            onClick={() => {
              setOpen(false)
              if (live) logout()
              else onLive()
            }}
          >
            {live ? 'Switch to demo' : 'Access live workspace'}
            <ChevronRight size={15} />
          </button>
        </div>

        <nav aria-label="Main menu">
          {groups.map(group => (
            <div className="nav-group" key={group.name}>
              <p className="nav-group-label">{group.name}</p>
              {group.items.map(({ label, path, icon: Icon }) => (
                <NavLink key={path} to={path} end={path === '/'}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) => `nav-item ${isActive ? 'nav-active' : ''}`}>
                  <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="account">
            <div className="avatar" aria-hidden="true">A</div>
            <div className="account-info"><strong>{live ? 'Administrator' : 'Demo visitor'}</strong>
            <small>{live ? 'Tomato production' : 'Tomato demo'}</small></div>
            {live && (
              <button className="icon-button logout" onClick={logout}
                aria-label="Sign out" title="Sign out">
                <LogOut size={18} />
              </button>
            )}
          </div>
        </div>
      </aside>
      <div className="workspace" inert={open || undefined}>
        <header className="topbar">
          <button ref={menuRef} type="button" className="mobile-menu icon-button" onClick={() => setOpen(true)} aria-label="Open navigation" aria-controls="workspace-nav" aria-expanded={open}><Menu size={21} /></button>
          <div className="breadcrumb"><span>Platform</span><ChevronRight size={14} aria-hidden="true" /><strong>{page?.label || 'Overview'}</strong></div>
          <form className="global-search" role="search" onSubmit={event => {
            event.preventDefault()
            navigate(`/traces?search=${encodeURIComponent(search.trim())}`)
          }}>
            <Search size={17} aria-hidden="true" />
            <input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Find traces..." aria-label="Search requests, traces" />
          </form>
        </header>
        <main className="main-content" id="main-content" tabIndex={-1}>
          {!live && (
            <div className="demo-notice" role="status">
              <strong>Demo data</strong>
              <span>Illustrative records. Sign in to make live changes or requests.</span>
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  )
}
