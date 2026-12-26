import { useState, type ReactNode } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  ArrowLeftRight,
  Award,
  Bell,
  ClipboardList,
  FileCheck2,
  Flag,
  HeartHandshake,
  House,
  LayoutDashboard,
  LifeBuoy,
  ListChecks,
  LogOut,
  Menu,
  PlusCircle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Siren,
  UserRound,
  Users,
  X,
} from 'lucide-react';
import { useAppStore } from '../store/useAppStore';
import { Avatar, Logo } from './ui';
import { AlertPopup } from './AlertPopup';
import { cn, formatLongDate, timeAgo } from '../lib/utils';

interface NavItem {
  to: string;
  label: string;
  icon: typeof House;
  end?: boolean;
  badge?: number;
}

function BottomNav({ items, accent = 'emerald' }: { items: NavItem[]; accent?: 'emerald' | 'gold' }) {
  return (
    <nav className={cn('bottom-nav', `bottom-nav--${accent}`)} aria-label="Primary">
      {items.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => cn('bottom-nav__item', isActive && 'is-active')}>
          <span className="bottom-nav__icon">
            <item.icon size={21} strokeWidth={2} />
            {Boolean(item.badge) && <span className="nav-dot">{item.badge}</span>}
          </span>
          <span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );
}

function MobileTop({ tone = 'citizen', sos = false }: { tone?: 'citizen' | 'volunteer'; sos?: boolean }) {
  const unread = useAppStore((s) => s.notifications.filter((n) => n.audience === tone && !n.read).length);
  const bellTo = tone === 'citizen' ? '/citizen/notifications' : '/volunteer/notifications';
  return (
    <header className="mobile-top">
      <Link to={`/${tone}/home`} className="mobile-top__brand" aria-label="HelpX home">
        <Logo size="sm" />
      </Link>
      <div className="mobile-top__actions">
        {sos && (
          <Link to="/citizen/sos" className="sos-pill">
            <Siren size={15} /> SOS
          </Link>
        )}
        <Link to={bellTo} className="icon-btn icon-btn--plain icon-btn--md mobile-top__bell" aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}>
          <Bell size={20} />
          {unread > 0 && <span className="nav-dot">{unread}</span>}
        </Link>
      </div>
    </header>
  );
}

function SideNav({
  role,
  items,
  footer,
  switchLabel,
}: {
  role: 'citizen' | 'volunteer';
  items: NavItem[];
  footer: ReactNode;
  switchLabel: string;
}) {
  return (
    <aside className={cn('side', `side--${role}`)}>
      <div className="side__top">
        <Link to="/" className="side__brand" aria-label="HelpX — switch app">
          <Logo />
        </Link>
        <div className="side__role">
          <span className="side__role-icon">{role === 'citizen' ? <HeartHandshake size={15} /> : <ShieldCheck size={15} />}</span>
          <span>
            <b>{role === 'citizen' ? 'Citizen app' : 'Volunteer app'}</b>
            <small>{role === 'citizen' ? 'Get help nearby' : 'Give a little time'}</small>
          </span>
        </div>
      </div>
      <nav className="side__nav" aria-label="Primary">
        <p className="side__nav-label">Menu</p>
        {items.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => cn('side__link', isActive && 'is-active')}>
            <item.icon size={19} strokeWidth={1.9} />
            <span>{item.label}</span>
            {Boolean(item.badge) && <span className="side__badge">{item.badge}</span>}
          </NavLink>
        ))}
      </nav>
      <div className="side__spacer" />
      {role === 'citizen' && (
        <Link to="/citizen/sos" className="side__sos">
          <span className="side__sos-icon">
            <Siren size={20} />
          </span>
          <span>
            <b>Emergency?</b>
            <small>Call 112 or alert volunteers</small>
          </span>
        </Link>
      )}
      {footer}
      <Link to="/" className="side__switch">
        <ArrowLeftRight size={15} /> {switchLabel}
      </Link>
    </aside>
  );
}

/* ───────────────────────────── Citizen shell ───────────────────────────── */

export function CitizenShell() {
  const verification = useAppStore((s) => s.citizen.verification.status);
  const profile = useAppStore((s) => s.citizen.profile);
  const unread = useAppStore((s) => s.notifications.filter((n) => n.audience === 'citizen' && !n.read).length);

  const items: NavItem[] = [
    { to: '/citizen/home', label: 'Home', icon: House, end: true },
    { to: '/citizen/requests/new', label: 'New request', icon: PlusCircle },
    { to: '/citizen/notifications', label: 'Notifications', icon: Bell, badge: unread || undefined },
    { to: '/citizen/verification', label: 'Verification', icon: FileCheck2 },
    { to: '/citizen/profile', label: 'Profile & settings', icon: UserRound },
  ];
  const bottomItems: NavItem[] = [
    { to: '/citizen/home', label: 'Home', icon: House, end: true },
    { to: '/citizen/requests/new', label: 'Request', icon: PlusCircle },
    { to: '/citizen/notifications', label: 'Alerts', icon: Bell, badge: unread || undefined },
    { to: '/citizen/profile', label: 'Profile', icon: UserRound },
  ];

  return (
    <div className="app-frame app-frame--citizen">
      <SideNav
        role="citizen"
        items={items}
        switchLabel="Switch to volunteer app"
        footer={
          <Link to="/citizen/profile" className="side__user">
            <Avatar name={profile.name} color="#B85C45" size="sm" />
            <span className="side__user-copy">
              <b>{profile.name}</b>
              <small className={verification === 'approved' ? 'is-verified' : 'is-pending'}>
                {verification === 'approved' ? 'Verified citizen' : verification === 'pending' ? 'Verification pending' : verification === 'rejected' ? 'Verification needs attention' : 'Not verified yet'}
              </small>
            </span>
          </Link>
        }
      />
      <div className="app-main">
        <MobileTop tone="citizen" sos />
        <main className="page">
          <Outlet />
        </main>
        <BottomNav items={bottomItems} />
      </div>
    </div>
  );
}

/* ───────────────────────────── Volunteer shell ───────────────────────────── */

export function VolunteerShell() {
  const profile = useAppStore((s) => s.volunteer.profile);
  const verification = useAppStore((s) => s.volunteer.verification.status);
  const unread = useAppStore((s) => s.notifications.filter((n) => n.audience === 'volunteer' && !n.read).length);

  const items: NavItem[] = [
    { to: '/volunteer/home', label: 'Home', icon: House, end: true },
    { to: '/volunteer/tasks', label: 'My tasks', icon: ClipboardList },
    { to: '/volunteer/points', label: 'Points & certificates', icon: Award },
    { to: '/volunteer/notifications', label: 'Notifications', icon: Bell, badge: unread || undefined },
    { to: '/volunteer/verification', label: 'Verification', icon: ShieldCheck },
    { to: '/volunteer/profile', label: 'Profile', icon: UserRound },
  ];
  const bottomItems: NavItem[] = [
    { to: '/volunteer/home', label: 'Home', icon: House, end: true },
    { to: '/volunteer/tasks', label: 'Tasks', icon: ClipboardList },
    { to: '/volunteer/points', label: 'Points', icon: Award },
    { to: '/volunteer/profile', label: 'Profile', icon: UserRound },
  ];

  return (
    <div className="app-frame app-frame--volunteer">
      <SideNav
        role="volunteer"
        items={items}
        switchLabel="Switch to citizen app"
        footer={
          <Link to="/volunteer/profile" className="side__user">
            <Avatar name={profile.name} color="#14634E" size="sm" />
            <span className="side__user-copy">
              <b>{profile.name}</b>
              <small className={verification === 'approved' ? 'is-verified' : 'is-pending'}>
                {verification === 'approved'
                ? profile.ratingCount > 0
                  ? `${profile.volunteerCode} · ${profile.rating.toFixed(1)}★`
                  : `${profile.volunteerCode} · New volunteer`
                : verification === 'pending'
                  ? 'Verification pending'
                  : verification === 'rejected'
                    ? 'Verification needs attention'
                    : 'Not verified yet'}
              </small>
            </span>
          </Link>
        }
      />
      <div className="app-main">
        <MobileTop tone="volunteer" />
        <main className="page">
          <Outlet />
        </main>
        <BottomNav items={bottomItems} accent="gold" />
      </div>
      <AlertPopup />
    </div>
  );
}

/* ───────────────────────────── Admin shell ───────────────────────────── */

interface AdminNavItem {
  to: string;
  label: string;
  icon: typeof House;
  end?: boolean;
  badge?: number;
  tone?: 'coral';
}

export function AdminShell() {
  const [open, setOpen] = useState(false);
  const admin = useAppStore((s) => s.admin);
  const adminLogout = useAppStore((s) => s.adminLogout);
  const syncing = useAppStore((s) => s.syncing);
  const lastSyncedAt = useAppStore((s) => s.lastSyncedAt);
  const syncError = useAppStore((s) => s.syncError);
  const navigate = useNavigate();
  const pendingVerifications = useAppStore((s) => s.verificationQueue.filter((v) => v.status === 'pending').length);
  const activeSos = useAppStore((s) => s.sosAlerts.filter((a) => a.status === 'alerting' || a.status === 'acknowledged' || a.status === 'escalated').length);
  const openReports = useAppStore((s) => s.safetyReports.filter((r) => r.status === 'open').length + s.disputes.filter((d) => d.status === 'open').length);

  const groups: { label: string; items: AdminNavItem[] }[] = [
    {
      label: 'Operate',
      items: [
        { to: '/admin', label: 'Overview', icon: LayoutDashboard, end: true },
        { to: '/admin/sos', label: 'SOS monitor', icon: LifeBuoy, badge: activeSos || undefined, tone: 'coral' },
        { to: '/admin/requests', label: 'Requests', icon: ListChecks },
      ],
    },
    {
      label: 'Trust & safety',
      items: [
        { to: '/admin/verifications', label: 'Verification queue', icon: FileCheck2, badge: pendingVerifications || undefined },
        { to: '/admin/reports', label: 'Reports & disputes', icon: Flag, badge: openReports || undefined },
        { to: '/admin/users', label: 'Users', icon: Users },
      ],
    },
    {
      label: 'Programme',
      items: [
        { to: '/admin/points', label: 'Points & certificates', icon: Award },
        { to: '/admin/settings', label: 'Settings', icon: Settings },
      ],
    },
  ];

  const sidebar = (
    <div className="admin-side">
      <div className="admin-side__head">
        <Link to="/admin" className="admin-side__brand" aria-label="HelpX admin overview" onClick={() => setOpen(false)}>
          <Logo tone="light" />
        </Link>
        <button type="button" className="admin-side__close" aria-label="Close menu" onClick={() => setOpen(false)}>
          <X size={20} />
        </button>
        <div className="admin-side__workspace">
          <span className="admin-side__workspace-icon">
            <ShieldAlert size={15} />
          </span>
          <span>
            <b>Operations console</b>
            <small>HelpX · New Delhi</small>
          </span>
        </div>
      </div>
      <nav className="admin-side__nav" aria-label="Admin">
        {groups.map((group) => (
          <div key={group.label} className="admin-side__group">
            <p>{group.label}</p>
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setOpen(false)}
                className={({ isActive }) => cn('admin-side__link', isActive && 'is-active')}
              >
                <item.icon size={18} strokeWidth={1.9} />
                <span>{item.label}</span>
                {Boolean(item.badge) && <span className={cn('admin-side__badge', item.tone === 'coral' && 'is-coral')}>{item.badge}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="admin-side__foot">
        <div className="admin-side__user">
          <Avatar name={admin.profile.name} initials={admin.profile.initials} color="#F2A93B" size="sm" style={{ color: '#13241D' }} />
          <span>
            <b>{admin.profile.name}</b>
            <small>{admin.profile.role}</small>
          </span>
        </div>
        <div className="admin-side__foot-actions">
          <Link to="/" className="admin-side__foot-link">
            <ArrowLeftRight size={15} /> Apps
          </Link>
          <button
            type="button"
            className="admin-side__foot-link"
            onClick={() => {
              void adminLogout().then(() => navigate('/admin/login', { replace: true }));
            }}
          >
            <LogOut size={15} /> Sign out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="admin-frame">
      <aside className="admin-frame__side">{sidebar}</aside>
      {open && (
        <div className="admin-drawer" onMouseDown={(e) => e.target === e.currentTarget && setOpen(false)}>
          <div className="admin-drawer__panel">{sidebar}</div>
        </div>
      )}
      <div className="admin-main">
        <header className="admin-top">
          <button type="button" className="admin-top__menu" aria-label="Open menu" onClick={() => setOpen(true)}>
            <Menu size={21} />
          </button>
          <div className="admin-top__title">
            <span className="live-pill" title={syncError ?? undefined}>
              <span className={`live-dot ${syncError ? 'live-dot--amber' : 'live-dot--emerald'}`} />{' '}
              {syncing ? 'Syncing…' : lastSyncedAt ? `Synced ${timeAgo(lastSyncedAt)}` : 'Server data'}
            </span>
            <span className="admin-top__date">{formatLongDate(new Date())}</span>
          </div>
          <div className="admin-top__right">
            <Avatar name={admin.profile.name} initials={admin.profile.initials} color="#F2A93B" size="sm" style={{ color: '#13241D' }} />
          </div>
        </header>
        <main className="admin-page">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
