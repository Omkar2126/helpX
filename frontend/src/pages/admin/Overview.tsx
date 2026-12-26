import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  BadgeCheck,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  Flag,
  Gauge,
  HeartHandshake,
  LifeBuoy,
  ListChecks,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Users,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { getCategory, sosCategoryLabel } from '../../data/catalog';
import { Button } from '../../components/ui';
import { PriorityBadge, StatusBadge } from '../../components/glyphs';
import { AdminHead, AdminStat } from './parts';
import { cn, formatElapsed, formatNumber, pluralize, timeAgo } from '../../lib/utils';

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

const ACTION_TONES: Record<string, string> = {
  'sos.raised': 'coral',
  'sos.acknowledged': 'coral',
  'sos.resolved': 'emerald',
  'sos.cancelled': 'neutral',
  'sos.authorities_contacted': 'gold',
  'verification.submitted': 'sky',
  'verification.approved': 'emerald',
  'verification.rejected': 'rose',
  'safety.report.created': 'rose',
  'safety.resolved': 'emerald',
  'safety.dismissed': 'neutral',
  'dispute.resolved': 'emerald',
  'account.suspended': 'rose',
  'account.restored': 'emerald',
  'account.deletion_requested': 'amber',
  'points.adjusted': 'violet',
  'certificate.issued': 'gold',
  'certificate.revoked': 'rose',
  'settings.updated': 'sky',
};

export function AdminOverview() {
  const navigate = useNavigate();

  const admin = useAppStore((s) => s.admin);
  const metrics = useAppStore((s) => s.adminMetrics);
  const requests = useAppStore((s) => s.requests);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const verificationQueue = useAppStore((s) => s.verificationQueue);
  const safetyReports = useAppStore((s) => s.safetyReports);
  const disputes = useAppStore((s) => s.disputes);
  const adminUsers = useAppStore((s) => s.adminUsers);
  const adminActions = useAppStore((s) => s.adminActions);
  const [now, setNow] = useState(Date.now());

  const liveSos = useMemo(
    () => sosAlerts.filter((a) => a.status === 'alerting' || a.status === 'acknowledged' || a.status === 'escalated'),
    [sosAlerts],
  );
  const activeSos = liveSos.filter((a) => a.status === 'alerting' || a.status === 'escalated');
  const acknowledgedSos = liveSos.filter((a) => a.status === 'acknowledged');
  const hasLive = liveSos.length > 0;

  useEffect(() => {
    if (!hasLive) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [hasLive]);

  const pendingVerifications = useMemo(
    () => verificationQueue.filter((v) => v.status === 'pending'),
    [verificationQueue],
  );
  const openReports = useMemo(() => safetyReports.filter((r) => r.status === 'open'), [safetyReports]);
  const openDisputes = useMemo(() => disputes.filter((d) => d.status === 'open'), [disputes]);

  const openRequests = useMemo(
    () => requests.filter((r) => ['open', 'offers', 'assigned', 'in_progress', 'awaiting_confirmation'].includes(r.status)),
    [requests],
  );
  const completedCount = requests.filter((r) => r.status === 'completed').length;
  const pendingDeletions = adminUsers.filter((u) => u.status === 'pending_deletion');

  const openReportsCount = metrics?.safetyReportsOpen ?? openReports.length;
  const openDisputesCount = metrics?.disputesOpen ?? openDisputes.length;
  const pendingVerificationsCount = metrics?.pendingVerifications ?? pendingVerifications.length;

  const attentionCount =
    activeSos.length +
    acknowledgedSos.length +
    pendingVerifications.length +
    openReports.length +
    openDisputes.length +
    pendingDeletions.length;

  const statusBreakdown = useMemo(() => {
    const groups: { key: string; label: string; tone: string }[] = [
      { key: 'open,offers', label: 'Finding volunteers', tone: 'sky' },
      { key: 'assigned,in_progress', label: 'In progress', tone: 'emerald' },
      { key: 'awaiting_confirmation', label: 'Awaiting confirmation', tone: 'gold' },
      { key: 'completed', label: 'Completed', tone: 'emerald' },
      { key: 'cancelled,expired,disputed', label: 'Canceled, expired or disputed', tone: 'neutral' },
    ];
    const total = Math.max(1, requests.length);
    return groups.map((g) => {
      const keys = g.key.split(',');
      const count = requests.filter((r) => keys.includes(r.status)).length;
      return { ...g, count, pct: Math.round((count / total) * 100) };
    });
  }, [requests]);

  const recentRequests = useMemo(
    () => requests.slice().sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()).slice(0, 6),
    [requests],
  );

  const attentionItems: Array<{
    key: string;
    tone: 'coral' | 'amber' | 'rose' | 'sky';
    icon: React.ReactNode;
    title: string;
    detail: string;
    to: string;
    cta: string;
  }> = [];

  activeSos.forEach((a) => {
    const secs = Math.max(0, Math.floor((now - new Date(a.createdAt).getTime()) / 1000));
    attentionItems.push({
      key: `sos-${a.id}`,
      tone: 'coral',
      icon: <Siren size={18} />,
      title: `${a.status === 'escalated' ? 'Escalated' : 'Live'} SOS · ${a.citizenName} in ${a.area}`,
      detail: `${sosCategoryLabel(a.category)} emergency · raised ${formatElapsed(secs)} ago · ${
        a.acknowledgedBy ? 'a volunteer acknowledged — review the alert' : 'no volunteer has acknowledged yet'
      }`,
      to: '/admin/sos',
      cta: 'Open monitor',
    });
  });
  acknowledgedSos
    .forEach((a) => {
      const responder = a.recipients.find((r) => r.status === 'acknowledged' || r.volunteerId === a.acknowledgedBy);
      attentionItems.push({
        key: `sos-ack-${a.id}`,
        tone: 'amber',
        icon: <LifeBuoy size={18} />,
        title: `SOS being handled · ${a.citizenName} in ${a.area}`,
        detail: `${responder?.name ?? 'A volunteer'} acknowledged ${timeAgo(a.acknowledgedAt ?? a.createdAt)}. Confirm the outcome and close the alert.`,
        to: '/admin/sos',
        cta: 'Open monitor',
      });
    });
  if (pendingVerifications.length > 0) {
    attentionItems.push({
      key: 'verif',
      tone: 'sky',
      icon: <FileCheck2 size={18} />,
      title: `${pluralize(pendingVerifications.length, 'verification application')} waiting`,
      detail: pendingVerifications
        .slice(0, 3)
        .map((v) => v.applicantName)
        .join(', '),
      to: '/admin/verifications',
      cta: 'Review queue',
    });
  }
  openReports.forEach((r) => {
    attentionItems.push({
      key: `rep-${r.id}`,
      tone: 'rose',
      icon: <Flag size={18} />,
      title: `Safety report · ${r.reportedName}`,
      detail: `${r.category} · raised by ${r.reporterName} (${r.reporterRole}) ${timeAgo(r.createdAt)}`,
      to: '/admin/reports',
      cta: 'Triage report',
    });
  });
  openDisputes.forEach((d) => {
    attentionItems.push({
      key: `disp-${d.id}`,
      tone: 'amber',
      icon: <AlertTriangle size={18} />,
      title: `Dispute · ${d.requestTitle}`,
      detail: `${d.raisedBy} (${d.raisedByRole}) vs ${d.against} · ${timeAgo(d.createdAt)}`,
      to: '/admin/reports?tab=disputes',
      cta: 'Review dispute',
    });
  });
  if (pendingDeletions.length > 0) {
    attentionItems.push({
      key: 'deletions',
      tone: 'sky',
      icon: <Users size={18} />,
      title: `${pluralize(pendingDeletions.length, 'account deletion request')}`,
      detail: pendingDeletions.map((u) => u.name).join(', '),
      to: '/admin/users?filter=pending_deletion',
      cta: 'View users',
    });
  }

  return (
    <div className="admin-stack">
      {hasLive && activeSos.length > 0 && (
        <Link to="/admin/sos" className="admin-sos-strip">
          <span className="admin-sos-strip__pulse" aria-hidden />
          <span className="admin-sos-strip__icon">
            <Siren size={22} />
          </span>
          <span className="admin-sos-strip__copy">
            <b>
              {pluralize(activeSos.length, 'live SOS alert')} waiting for a volunteer
            </b>
            <small>
              {activeSos
                .map((a) => `${a.citizenName.split(' ')[0]} · ${sosCategoryLabel(a.category)} · ${a.area}`)
                .join('  |  ')}
            </small>
          </span>
          <span className="admin-sos-strip__cta">
            Open SOS monitor <ArrowRight size={16} />
          </span>
        </Link>
      )}

      <AdminHead
        eyebrow="Operations overview"
        title={
          <>
            {greeting()}, {admin.profile.name.split(' ')[0]}.
          </>
        }
        lede={
          attentionCount > 0
            ? `You have ${pluralize(attentionCount, 'item')} needing attention across safety, verification and live operations.`
            : 'Nothing is waiting for admin action right now — check the queues below for the latest records.'
        }
        actions={
          <Button leftIcon={<LifeBuoy size={16} />} onClick={() => navigate('/admin/sos')}>
            SOS monitor
          </Button>
        }
      />

      {/* Stats */}
      <section className="admin-stats-grid" aria-label="Key numbers">
        <AdminStat
          label="Live SOS alerts"
          value={liveSos.length}
          hint={activeSos.length > 0 ? `${activeSos.length} awaiting acknowledgement` : 'No live emergencies'}
          icon={<Siren size={20} />}
          tone={activeSos.length > 0 ? 'coral' : 'emerald'}
          to="/admin/sos"
        />
        <AdminStat
          label="Pending verifications"
          value={pendingVerificationsCount}
          hint={`${metrics?.pendingQualifications ?? 0} qualification${(metrics?.pendingQualifications ?? 0) === 1 ? '' : 's'} also waiting`}
          icon={<FileCheck2 size={20} />}
          tone="sky"
          to="/admin/verifications"
        />
        <AdminStat
          label="Open requests"
          value={metrics?.openRequests ?? 0}
          hint={`${metrics?.activeAssignments ?? 0} active assignment${(metrics?.activeAssignments ?? 0) === 1 ? '' : 's'}`}
          icon={<ListChecks size={20} />}
          tone="emerald"
          to="/admin/requests"
        />
        <AdminStat
          label="Open reports & disputes"
          value={openReportsCount + openDisputesCount}
          hint={`${openReportsCount} safety · ${openDisputesCount} dispute${openDisputesCount === 1 ? '' : 's'}`}
          icon={<Flag size={20} />}
          tone={openReportsCount + openDisputesCount > 0 ? 'coral' : 'emerald'}
          to="/admin/reports"
        />
        <AdminStat
          label="Approved volunteers"
          value={metrics?.approvedVolunteers ?? 0}
          hint={`of ${metrics?.totalVolunteers ?? 0} volunteers · ${metrics?.totalCitizens ?? 0} citizens`}
          icon={<BadgeCheck size={20} />}
          tone="gold"
          to="/admin/users"
        />
        <AdminStat
          label="Tasks completed"
          value={metrics?.completedTasks ?? completedCount}
          hint={`${completedCount} completed request${completedCount === 1 ? '' : 's'} in the loaded list`}
          icon={<HeartHandshake size={20} />}
          tone="violet"
          to="/admin/requests"
        />
        <AdminStat
          label="Points awarded"
          value={formatNumber(metrics?.pointsAwardedTotal ?? 0)}
          hint="Lifetime points credited to volunteers"
          icon={<Award size={20} />}
          tone="ink"
          to="/admin/points"
        />
        <AdminStat
          label="Qualifications waiting"
          value={metrics?.pendingQualifications ?? 0}
          hint="Skill qualifications awaiting review"
          icon={<ShieldCheck size={20} />}
          tone="emerald"
          to="/admin/verifications"
        />
      </section>

      <div className="admin-cols">
        <div className="admin-col-main">
          {/* Needs attention */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Queue</p>
                <h2 className="admin-card__title">Needs attention</h2>
              </div>
              <span className={cn('pill', attentionCount > 0 ? 'pill--coral' : 'pill--emerald')}>
                {attentionCount > 0 ? `${attentionCount} open` : 'All clear'}
              </span>
            </div>

            {attentionItems.length === 0 ? (
              <div className="admin-clear">
                <span className="admin-clear__icon">
                  <CheckCircle2 size={24} />
                </span>
                <div>
                  <b>Nothing needs you right now</b>
                  <p>Live SOS alerts, verification decisions and reports will appear here the moment any of them arrive.</p>
                </div>
              </div>
            ) : (
              <ul className="attention-list">
                {attentionItems.map((item) => (
                  <li key={item.key} className={cn('attention-item', `attention-item--${item.tone}`)}>
                    <span className="attention-item__icon">{item.icon}</span>
                    <div className="attention-item__copy">
                      <b>{item.title}</b>
                      <small>{item.detail}</small>
                    </div>
                    <Link to={item.to} className="attention-item__cta">
                      {item.cta} <ArrowRight size={14} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Recent requests */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Request flow</p>
                <h2 className="admin-card__title">Latest requests</h2>
              </div>
              <Link to="/admin/requests" className="text-link text-link--sm">
                All requests <ArrowRight size={14} />
              </Link>
            </div>

            <div className="admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Request</th>
                    <th>Citizen</th>
                    <th>Priority</th>
                    <th>Status</th>
                    <th>Volunteer</th>
                    <th>Posted</th>
                  </tr>
                </thead>
                <tbody>
                  {recentRequests.map((r) => (
                    <tr key={r.id} onClick={() => navigate('/admin/requests')} className="is-clickable">
                      <td>
                        <b className="admin-table__title">{r.title}</b>
                        <span className="admin-table__sub">
                          {getCategory(r.category).label} · {r.area}
                        </span>
                      </td>
                      <td>{r.citizenName}</td>
                      <td>
                        <PriorityBadge priority={r.priority} withDot={false} />
                      </td>
                      <td>
                        <StatusBadge status={r.status} />
                      </td>
                      <td>{r.volunteer?.name ?? '—'}</td>
                      <td className="is-nowrap">{timeAgo(r.createdAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Request mix */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">At a glance</p>
                <h2 className="admin-card__title">Where requests stand</h2>
              </div>
              <span className="pill pill--neutral">
                <ClipboardList size={13} /> {requests.length} total
              </span>
            </div>
            <div className="mix-bars">
              {statusBreakdown.map((s) => (
                <div key={s.key} className="mix-row">
                  <span className="mix-row__label">{s.label}</span>
                  <div className="mix-row__track">
                    <span className={cn('mix-row__fill', `mix-row__fill--${s.tone}`)} style={{ width: `${Math.max(2, s.pct)}%` }} />
                  </div>
                  <span className="mix-row__value">
                    {s.count} <small>{s.pct}%</small>
                  </span>
                </div>
              ))}
            </div>
            <p className="admin-card__fine">
              <ShieldAlert size={14} /> Requests classified as emergencies get one-tap call to 112 guidance and are
              flagged for the safety team — they never go through volunteer matching.
            </p>
          </section>
        </div>

        <aside className="admin-col-side">
          {/* Safety stance */}
          <section className="admin-card admin-card--dark">
            <span className="admin-card__dark-pill">
              <ShieldCheck size={14} /> Safety protocol
            </span>
            <h2 className="admin-card__title">HelpX never dispatches emergency services</h2>
            <p className="admin-card__dark-copy">
              The citizen always gets a one-tap <b>Call 112</b>. If an admin personally phones the authorities, log it on
              the SOS record so the timeline is accurate.
            </p>
            <Link to="/admin/sos" className="btn btn--gold btn--sm">
              <span className="btn__label">Open SOS monitor</span>
            </Link>
          </section>

          {/* Activity */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Audit trail</p>
                <h2 className="admin-card__title">Recent activity</h2>
              </div>
              <Activity size={17} className="admin-card__head-icon" />
            </div>
            <ol className="admin-activity">
              {adminActions.slice(0, 8).map((a) => (
                <li key={a.id}>
                  <span className={cn('admin-activity__dot', `admin-activity__dot--${ACTION_TONES[a.action] ?? 'neutral'}`)} />
                  <div>
                    <b>{a.action.replace(/[._]/g, ' ')}</b>
                    <p>
                      {a.detail ||
                        `${a.entityType ?? 'record'}${a.entity ? ` ${a.entity.slice(0, 8)}…` : ''}`}
                    </p>
                    <small>
                      {a.actor} · {timeAgo(a.at)}
                    </small>
                  </div>
                </li>
              ))}
            </ol>
          </section>

          {/* Quick links */}
          <section className="admin-card">
            <h2 className="admin-card__title">Shortcuts</h2>
            <div className="admin-shortcuts">
              <Link to="/admin/verifications" className="admin-shortcut">
                <span className="admin-shortcut__icon admin-shortcut__icon--sky">
                  <FileCheck2 size={18} />
                </span>
                <span>
                  <b>Verification queue</b>
                  <small>{pendingVerifications.length} pending</small>
                </span>
                <ArrowRight size={15} />
              </Link>
              <Link to="/admin/users" className="admin-shortcut">
                <span className="admin-shortcut__icon admin-shortcut__icon--gold">
                  <Users size={18} />
                </span>
                <span>
                  <b>Users</b>
                  <small>{adminUsers.length} accounts</small>
                </span>
                <ArrowRight size={15} />
              </Link>
              <Link to="/admin/points" className="admin-shortcut">
                <span className="admin-shortcut__icon admin-shortcut__icon--violet">
                  <Award size={18} />
                </span>
                <span>
                  <b>Points &amp; rewards</b>
                  <small>{formatNumber(metrics?.pointsAwardedTotal ?? 0)} points awarded</small>
                </span>
                <ArrowRight size={15} />
              </Link>
              <Link to="/admin/settings" className="admin-shortcut">
                <span className="admin-shortcut__icon admin-shortcut__icon--emerald">
                  <Gauge size={18} />
                </span>
                <span>
                  <b>Platform settings</b>
                  <small>Radii, bonuses, proof limits</small>
                </span>
                <ArrowRight size={15} />
              </Link>
            </div>
          </section>

          <section className="admin-card">
            <h2 className="admin-card__title">Programme health</h2>
            <ul className="admin-health">
              <li>
                <span>
                  <BadgeCheck size={15} /> Approved volunteers
                </span>
                <b>
                  {metrics?.approvedVolunteers ?? 0} / {metrics?.totalVolunteers ?? 0}
                </b>
              </li>
              <li>
                <span>
                  <HeartHandshake size={15} /> Active assignments
                </span>
                <b>{metrics?.activeAssignments ?? 0}</b>
              </li>
              <li>
                <span>
                  <ListChecks size={15} /> Completed tasks
                </span>
                <b>{metrics?.completedTasks ?? 0}</b>
              </li>
              <li>
                <span>
                  <Siren size={15} /> SOS alerts on record
                </span>
                <b>{formatNumber(metrics?.sosEventsTotal ?? 0)}</b>
              </li>
              <li>
                <span>
                  <Users size={15} /> Registered citizens
                </span>
                <b>{metrics?.totalCitizens ?? 0}</b>
              </li>
              <li>
                <span>
                  <ShieldAlert size={15} /> Open safety reports
                </span>
                <b>{openReportsCount}</b>
              </li>
            </ul>
          </section>
        </aside>
      </div>

    </div>
  );
}
