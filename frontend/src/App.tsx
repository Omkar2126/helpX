import { useEffect } from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { useAppStore } from './store/useAppStore';
import { scrollToTop } from './lib/utils';
import { AdminShell, CitizenShell, VolunteerShell } from './components/shells';
import { ToastHost } from './components/ui';
import { RoleGate } from './pages/RoleGate';
import { AdminLogin, CitizenWelcome, VolunteerWelcome } from './pages/Welcome';
import { CitizenVerification, VolunteerVerification } from './pages/shared/VerificationPage';
import { NotificationsPage } from './pages/shared/NotificationsPage';
import { CitizenHome } from './pages/citizen/Home';
import { CitizenNewRequest } from './pages/citizen/NewRequest';
import { CitizenAiReview } from './pages/citizen/AiReview';
import { CitizenOffers } from './pages/citizen/Offers';
import { CitizenActiveTask } from './pages/citizen/ActiveTask';
import { CitizenCompletion } from './pages/citizen/Completion';
import { CitizenSos } from './pages/citizen/Sos';
import { CitizenProfile } from './pages/citizen/Profile';
import { VolunteerHome } from './pages/volunteer/Home';
import { VolunteerRequestDetail } from './pages/volunteer/RequestDetail';
import { VolunteerTasks, VolunteerTaskDetail } from './pages/volunteer/Tasks';
import { VolunteerPoints } from './pages/volunteer/Points';
import { VolunteerProfile } from './pages/volunteer/Profile';
import { AdminOverview } from './pages/admin/Overview';
import { AdminVerificationQueue } from './pages/admin/VerificationQueue';
import { AdminRequests } from './pages/admin/Requests';
import { AdminSosMonitor } from './pages/admin/SosMonitor';
import { AdminReports } from './pages/admin/Reports';
import { AdminUsers } from './pages/admin/Users';
import { AdminPointsCerts } from './pages/admin/PointsCerts';
import { AdminSettings } from './pages/admin/Settings';

/* ───────────────────────────── Guards ───────────────────────────── */

function RequireCitizen() {
  const signedIn = useAppStore((s) => s.citizen.signedIn);
  return signedIn ? <Outlet /> : <Navigate to="/citizen/welcome" replace />;
}

function RequireVolunteer() {
  const signedIn = useAppStore((s) => s.volunteer.signedIn);
  return signedIn ? <Outlet /> : <Navigate to="/volunteer/welcome" replace />;
}

function RequireCitizenVerified() {
  const signedIn = useAppStore((s) => s.citizen.signedIn);
  const status = useAppStore((s) => s.citizen.verification.status);
  if (!signedIn) return <Navigate to="/citizen/welcome" replace />;
  if (status !== 'approved') return <Navigate to="/citizen/verification" replace />;
  return <Outlet />;
}

function RequireVolunteerVerified() {
  const signedIn = useAppStore((s) => s.volunteer.signedIn);
  const status = useAppStore((s) => s.volunteer.verification.status);
  if (!signedIn) return <Navigate to="/volunteer/welcome" replace />;
  if (status !== 'approved') return <Navigate to="/volunteer/verification" replace />;
  return <Outlet />;
}

function RequireAdmin() {
  const signedIn = useAppStore((s) => s.admin.signedIn);
  return signedIn ? <Outlet /> : <Navigate to="/admin/login" replace />;
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    scrollToTop();
  }, [pathname]);
  return null;
}

/* ───────────────────────────── Routes ───────────────────────────── */

function BootSplash() {
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        background: 'var(--paper, #f6f2ea)',
        color: 'var(--ink, #14201b)',
        fontFamily: "'Plus Jakarta Sans Variable', system-ui, sans-serif",
      }}
    >
      <div style={{ textAlign: 'center' }}>
        <div
          style={{
            width: 56,
            height: 56,
            margin: '0 auto 16px',
            borderRadius: 18,
            display: 'grid',
            placeItems: 'center',
            background: '#0F5F4C',
            color: '#FBF7EF',
            fontSize: 28,
            fontWeight: 800,
          }}
        >
          H
        </div>
        <div style={{ fontSize: 15, fontWeight: 600 }}>HelpX</div>
        <div style={{ marginTop: 6, fontSize: 13, opacity: 0.7 }}>Restoring your session…</div>
      </div>
    </div>
  );
}

export default function App() {
  const bootstrapped = useAppStore((s) => s.bootstrapped);
  const loading = useAppStore((s) => s.loading);
  const authRole = useAppStore((s) => s.authRole);
  const bootstrap = useAppStore((s) => s.bootstrap);
  const stopSync = useAppStore((s) => s.stopSync);

  useEffect(() => {
    void bootstrap();
    return () => stopSync();
  }, [bootstrap, stopSync]);

  if (!bootstrapped || (loading && !authRole)) return <BootSplash />;

  return (
    <BrowserRouter>
      <ScrollToTop />

      <Routes>
        {/* Public */}
        <Route path="/" element={<RoleGate />} />
        <Route path="/citizen/welcome" element={<CitizenWelcome />} />
        <Route path="/volunteer/welcome" element={<VolunteerWelcome />} />
        <Route path="/admin/login" element={<AdminLogin />} />

        {/* Citizen app */}
        <Route path="/citizen" element={<RequireCitizen />}>
          <Route element={<CitizenShell />}>
            <Route path="verification" element={<CitizenVerification />} />
            <Route path="notifications" element={<NotificationsPage audience="citizen" />} />
            <Route path="profile" element={<CitizenProfile />} />
            <Route path="sos" element={<CitizenSos />} />
          </Route>
          <Route element={<RequireCitizenVerified />}>
            <Route element={<CitizenShell />}>
              <Route path="home" element={<CitizenHome />} />
              <Route path="requests/new" element={<CitizenNewRequest />} />
              <Route path="requests/new/review" element={<CitizenAiReview />} />
              <Route path="requests/:id/offers" element={<CitizenOffers />} />
              <Route path="requests/:id/task" element={<CitizenActiveTask />} />
              <Route path="requests/:id/complete" element={<CitizenCompletion />} />
            </Route>
          </Route>
        </Route>

        {/* Volunteer app */}
        <Route path="/volunteer" element={<RequireVolunteer />}>
          <Route element={<VolunteerShell />}>
            <Route path="verification" element={<VolunteerVerification />} />
            <Route path="notifications" element={<NotificationsPage audience="volunteer" />} />
            <Route path="profile" element={<VolunteerProfile />} />
          </Route>
          <Route element={<RequireVolunteerVerified />}>
            <Route element={<VolunteerShell />}>
              <Route path="home" element={<VolunteerHome />} />
              <Route path="requests/:id" element={<VolunteerRequestDetail />} />
              <Route path="tasks" element={<VolunteerTasks />} />
              <Route path="tasks/:id" element={<VolunteerTaskDetail />} />
              <Route path="points" element={<VolunteerPoints />} />
            </Route>
          </Route>
        </Route>

        {/* Admin console */}
        <Route path="/admin" element={<RequireAdmin />}>
          <Route element={<AdminShell />}>
            <Route index element={<AdminOverview />} />
            <Route path="sos" element={<AdminSosMonitor />} />
            <Route path="requests" element={<AdminRequests />} />
            <Route path="verifications" element={<AdminVerificationQueue />} />
            <Route path="reports" element={<AdminReports />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="points" element={<AdminPointsCerts />} />
            <Route path="settings" element={<AdminSettings />} />
          </Route>
        </Route>

        {/* Fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>

      <ToastHost />
    </BrowserRouter>
  );
}
