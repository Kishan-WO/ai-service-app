import { NavLink, Outlet } from 'react-router-dom'
import { useState } from 'react'
import { useAuth } from '../auth/AuthContext.jsx'
import { useTheme } from '../theme.js'
import Icon from './Icon.jsx'

const LINKS = [
  { to: '/chat', label: 'Chat', icon: 'chat' },
  { to: '/agent', label: 'Agent', icon: 'agent' },
  { to: '/ask', label: 'Ask', icon: 'ask' },
  { to: '/documents', label: 'Documents', icon: 'docs' },
  { to: '/search', label: 'Search', icon: 'search' },
  { to: '/study', label: 'Study', icon: 'study' },
  { to: '/study/materials', label: 'Study materials', icon: 'docs' },
  { to: '/mcp', label: 'MCP Tools', icon: 'mcp' },
  { to: '/memories', label: 'Memories', icon: 'memory' },
  { to: '/summarise', label: 'Summarise', icon: 'summarise' },
  { to: '/extract', label: 'Extract', icon: 'extract' },
  { to: '/route', label: 'Router', icon: 'route' },
]

const THEME_LABEL = { system: 'Theme: system', light: 'Theme: light', dark: 'Theme: dark' }

export default function Layout() {
  const { me, logout } = useAuth()
  const { mode, cycle } = useTheme()
  const [menuOpen, setMenuOpen] = useState(false)
  return (
    <div className="shell">
      <nav className={`sidebar${menuOpen ? ' mobile-open' : ''}`}>
        <div className="mobile-header">
          <div className="brand">
            <span className="logo">
              <Icon name="sparkle" size={18} />
            </span>
            AI Service
          </div>
          <div className="mobile-controls">
            <span className="avatar person-avatar"><Icon name="user" size={19} /></span>
            <button className="icon" onClick={cycle} title={THEME_LABEL[mode]} aria-label={THEME_LABEL[mode]}>
              <Icon name={mode === 'dark' ? 'moon' : 'sun'} />
            </button>
            <button className="icon" onClick={logout} title="Sign out" aria-label="Sign out">
              <Icon name="logout" />
            </button>
            <button
              type="button"
              className="icon menu-toggle"
              onClick={() => setMenuOpen((open) => !open)}
              aria-expanded={menuOpen}
              aria-controls="primary-navigation"
              aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            >
              <Icon name={menuOpen ? 'close' : 'menu'} />
            </button>
          </div>
        </div>
        <div className="sidebar-links" id="primary-navigation">
          {LINKS.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.to === '/study'}
              title={l.label}
              aria-label={l.label}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) => `nav${isActive ? ' active' : ''}`}
            >
              <Icon name={l.icon} />
              <span>{l.label}</span>
            </NavLink>
          ))}
        </div>
        <div className="spacer" />
        <div className="who desktop-who">
          <div className="avatar person-avatar"><Icon name="user" size={19} /></div>
          <div className="who-text">
            <div>{me.user.email}</div>
            <div className="muted small">{me.tenant.name}</div>
          </div>
          <button className="icon" onClick={cycle} title={THEME_LABEL[mode]} aria-label={THEME_LABEL[mode]}>
            <Icon name={mode === 'dark' ? 'moon' : 'sun'} />
          </button>
          <button className="icon" onClick={logout} title="Sign out" aria-label="Sign out">
            <Icon name="logout" />
          </button>
        </div>
      </nav>
      <main className="content">
        <Outlet />
      </main>
    </div>
  )
}
