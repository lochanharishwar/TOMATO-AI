import { useState } from 'react'

import {
  Activity,
  BookOpen,
  Bot,
  Code2,
  FlaskConical,
  Home,
  Layers3,
  LogOut,
  Menu,
  Search,
  X,
} from 'lucide-react'

import {
  NavLink,
  Outlet,
  useNavigate,
} from 'react-router-dom'

const navigation = [
  { label: 'Overview', path: '/', icon: Home, ready: true },
  { label: 'Gateway & Teams', path: '/gateway', icon: Layers3, ready: true },
  { label: 'Prompts & Evals', path: '/prompts', icon: FlaskConical, ready: true },
  { label: 'Traces', path: '/traces', icon: Activity, ready: true },
  { label: 'Refund Agent', path: '/agent', icon: Bot, ready: true },
  { label: 'API Playground', path: '/playground', icon: Code2, ready: true },
  { label: 'Documentation', path: '/documentation', icon: BookOpen, ready: true },
]

export function Brand() {
  return (
    <div className="brand">
      <div className="tomato-mark" aria-hidden="true">
        <i /><b />
      </div>
      <div>
        <strong>tomato.</strong>
        <span>AI Platform</span>
      </div>
    </div>
  )
}

export default function Layout({
  logout,
}: {
  logout: () => void
}) {
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState(false)

  return (
    <div className="app-shell">

      <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
        <Brand />

        <button
          className="mobile-close icon-button"
          onClick={() => setOpen(false)}
          aria-label="Close menu"
        >
          <X />
        </button>

        <nav>
          {navigation.map(({ label, path, icon: Icon, ready }, index) => (
            <div key={path} className={index === 5 ? 'nav-separated' : ''}>
              {ready ? (
                <NavLink
                  to={path}
                  end={path === '/'}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    `nav-item ${isActive ? 'nav-active' : ''}`
                  }
                >
                  <Icon size={19} strokeWidth={1.8} />
                  {label}
                </NavLink>
              ) : (
                <span
                  className="nav-item nav-disabled"
                  title="This page is completed in the next frontend stage"
                  aria-disabled="true"
                >
                  <Icon size={19} strokeWidth={1.8} />
                  {label}
                </span>
              )}
            </div>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="workspace-label">Tomato workspace</div>
          <button className="logout" onClick={logout}>
            <LogOut size={17} />
            Sign out
          </button>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <button
            className="mobile-menu icon-button"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu />
          </button>

          <span className="topbar-label">Platform administration</span>

          <form
            className="global-search"
            onSubmit={event => {
              event.preventDefault()
              navigate(`/traces?search=${encodeURIComponent(search)}`)
            }}
          >
            <Search size={18} />
            <input
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search requests, models, traces..."
              aria-label="Search traces"
            />
          </form>

          <div className="avatar" title="Administrator">K</div>
        </header>

        <main className="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}