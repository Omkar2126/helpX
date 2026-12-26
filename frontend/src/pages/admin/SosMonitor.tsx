import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  History,
  Info,
  MapPin,
  Phone,
  PhoneCall,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Siren,
  UserRound,
  Users,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { sosCategoryLabel } from '../../data/catalog';
import { Button, EmptyState, Field, InlineNotice, Modal, Segmented, Textarea } from '../../components/ui';
import { SOSGlyph } from '../../components/glyphs';
import { AreaMap } from '../../components/MapPicker';
import { AdminHead, AdminStat } from './parts';
import { cn, formatDate, formatElapsed, formatTime, telHref, timeAgo } from '../../lib/utils';
import type { SosAlert } from '../../types';

type HistoryFilter = 'all' | 'resolved' | 'canceled' | 'expired';

const OUTCOME_PRESETS = [
  'Volunteer reached the citizen and stayed until family arrived.',
  'Citizen confirmed they are safe. No further help needed.',
  'Citizen was connected to 112 and emergency services took over.',
  'False alarm — citizen confirmed it was raised by mistake.',
];

const RECIPIENT_STATUS: Record<SosAlert['recipients'][number]['status'], { label: string; pill: string }> = {
  queued: { label: 'Queued', pill: 'pill--neutral' },
  sent: { label: 'Notified', pill: 'pill--amber' },
  failed: { label: 'Delivery failed', pill: 'pill--coral' },
  invalid_token: { label: 'Unreachable', pill: 'pill--neutral' },
  acknowledged: { label: 'Responding', pill: 'pill--emerald' },
  expired: { label: 'Stood down', pill: 'pill--neutral' },
};

function LiveSosCard({
  alert,
  now,
  onResolve,
  onAuthorities,
}: {
  alert: SosAlert;
  now: number;
  onResolve: (alert: SosAlert) => void;
  onAuthorities: (alert: SosAlert) => void;
}) {
  const pushToast = useToastStore((s) => s.push);
  const elapsed = Math.max(0, Math.floor((now - new Date(alert.createdAt).getTime()) / 1000));
  const acknowledged = alert.status === 'acknowledged';
  const escalated = alert.status === 'escalated';
  const responder = alert.recipients.find(
    (r) => r.status === 'acknowledged' || r.volunteerId === alert.acknowledgedBy,
  );
  const waiting = alert.recipients.filter((r) => r.status !== 'acknowledged').length;
  const emergencyNumber = alert.officialEmergencyNumber || '112';
  const first = alert.citizenName.split(' ')[0];
  const timeline = [
    { id: 'created', at: alert.createdAt, label: 'SOS raised by citizen', detail: alert.description || undefined },
    ...(alert.acknowledgedAt
      ? [
          {
            id: 'ack',
            at: alert.acknowledgedAt,
            label: `Acknowledged by ${responder?.name ?? 'a verified adult volunteer'}`,
            detail: 'They can now see the exact location until the alert closes.',
          },
        ]
      : []),
    ...(alert.escalatedAt
      ? [
          {
            id: 'esc',
            at: alert.escalatedAt,
            label: 'Escalated to the HelpX support team',
            detail: !alert.authoritiesNotified
              ? 'No authorities have been contacted through HelpX for this alert.'
              : undefined,
          },
        ]
      : []),
    ...(alert.authoritiesNotified && alert.authoritiesAt
      ? [
          {
            id: 'auth',
            at: alert.authoritiesAt,
            label: 'Authorities contacted — logged manually by an admin',
            detail: alert.authoritiesNote,
          },
        ]
      : []),
    ...(alert.resolvedAt
      ? [
          {
            id: 'res',
            at: alert.resolvedAt,
            label: 'Closed by the HelpX team',
            detail:
              alert.outcomeNote ||
              'Outcome note was sent to the citizen’s notifications and kept in the admin action log.',
          },
        ]
      : []),
    ...(alert.canceledAt ? [{ id: 'can', at: alert.canceledAt, label: 'Closed by the citizen' }] : []),
  ].sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime());

  return (
    <article className={cn('sos-admin-card', acknowledged ? 'sos-admin-card--ack' : 'sos-admin-card--live')}>
      <header className="sos-admin-card__head">
        <div className="sos-admin-card__identity">
          <SOSGlyph category={alert.category} size="lg" />
          <div>
            <p className="eyebrow eyebrow--coral">
              {acknowledged
                ? 'Acknowledged · in progress'
                : escalated
                  ? 'Escalated · needs attention'
                  : 'Live · awaiting acknowledgement'}
            </p>
            <h2>
              {alert.citizenName} · {sosCategoryLabel(alert.category)} emergency
            </h2>
            <p className="sos-admin-card__meta">
              <MapPin size={14} /> {alert.area}, New Delhi · raised {timeAgo(alert.createdAt)} ({formatDate(alert.createdAt)} at{' '}
              {formatTime(alert.createdAt)})
            </p>
          </div>
        </div>
        <div className="sos-admin-card__timer">
          <span className="live-pill live-pill--coral">
            <span className="live-dot live-dot--coral" /> {acknowledged || escalated ? 'Open' : 'Live'}
          </span>
          <b>{formatElapsed(elapsed)}</b>
          <small>since raised</small>
        </div>
      </header>

      {alert.description && <blockquote className="sos-admin-card__desc">“{alert.description}”</blockquote>}

      <div className="sos-admin-card__grid">
        <div className="sos-admin-card__col">
          <span className="field__label">
            <MapPin size={14} /> Exact location on the alert record
          </span>
          <b className="sos-admin-card__address">{alert.exactAddress}</b>
          <span className="sos-admin-card__muted">{alert.area}, New Delhi</span>
          <div className="sos-admin-card__map">
            <AreaMap lat={alert.lat} lng={alert.lng} showLabels={false} markers={[{ lat: alert.lat, lng: alert.lng, tone: 'coral' }]} />
          </div>
        </div>

        <div className="sos-admin-card__col">
          <span className="field__label">
            <UserRound size={14} /> Citizen
          </span>
          <div className="sos-admin-card__citizen">
            <span className="avatar avatar--md" style={{ background: '#B85C45' }} aria-hidden>
              {alert.citizenName
                .split(/\s+/)
                .map((p) => p[0])
                .slice(0, 2)
                .join('')}
            </span>
            <div>
              <b>{alert.citizenName}</b>
              <small>
                Verified citizen
                {alert.citizenPhone ? ` · ${alert.citizenPhone}` : ' · no phone on account'}
              </small>
            </div>
          </div>
          <div className="sos-admin-card__actions-inline">
            {alert.citizenPhone && (
              <a href={telHref(alert.citizenPhone)} className="btn btn--secondary btn--sm">
                <span className="btn__icon">
                  <Phone size={15} />
                </span>
                <span className="btn__label">Call {first}</span>
              </a>
            )}
            <a href={`tel:${emergencyNumber}`} className="btn btn--danger btn--sm">
              <span className="btn__icon">
                <PhoneCall size={15} />
              </span>
              <span className="btn__label">Call {emergencyNumber}</span>
            </a>
          </div>

          <span className="field__label sos-admin-card__label-gap">
            <Users size={14} /> Volunteers alerted ({alert.recipients.length})
          </span>
          <ul className="sos-admin-card__recipients">
            {alert.recipients.map((r) => {
              const meta = RECIPIENT_STATUS[r.status];
              return (
                <li key={r.volunteerId} className={cn(r.status === 'acknowledged' && 'is-ack')}>
                  <span className="sos-admin-card__recip-avatar" aria-hidden>
                    {r.initials}
                  </span>
                  <div>
                    <b>{r.name}</b>
                    <small>
                      {r.volunteerCode ? `${r.volunteerCode} · ` : ''}
                      {r.distanceKm != null ? `${r.distanceKm} km away` : 'Distance not recorded'}
                    </small>
                  </div>
                  <span className={cn('pill', meta.pill)}>{meta.label}</span>
                </li>
              );
            })}
          </ul>
          {!acknowledged && (
            <p className="sos-admin-card__hint">
              <Info size={13} />{' '}
              {alert.recipients.length === 0
                ? `No opted-in adult volunteer was alerted for this SOS. The citizen is told to call ${emergencyNumber} for immediate danger.`
                : waiting === 0
                  ? `No volunteer has acknowledged yet. The citizen is told to call ${emergencyNumber} for immediate danger.`
                  : `${waiting} alerted volunteer${waiting === 1 ? '' : 's'} not acknowledged yet. The citizen is told to call ${emergencyNumber} for immediate danger.`}
            </p>
          )}
        </div>
      </div>

      {/* Authorities status */}
      <div className={cn('sos-admin-auth', alert.authoritiesNotified ? 'is-logged' : 'is-not')}>
        <span className="sos-admin-auth__icon">{alert.authoritiesNotified ? <CheckCircle2 size={20} /> : <ShieldAlert size={20} />}</span>
        <div className="sos-admin-auth__copy">
          {alert.authoritiesNotified ? (
            <>
              <b>Authorities contacted — logged manually by admin</b>
              <p>
                {alert.authoritiesNote} · logged {alert.authoritiesAt ? `${formatDate(alert.authoritiesAt)} at ${formatTime(alert.authoritiesAt)}` : ''}
              </p>
            </>
          ) : (
            <>
              <b>No authorities contacted through HelpX</b>
              <p>
                HelpX has not contacted police, ambulance or fire services for this alert. The citizen has a one-tap{' '}
                <b>Call {emergencyNumber}</b> on their SOS screen. If you phone emergency services yourself, log it here with
                what you said and when.
              </p>
            </>
          )}
        </div>
        {!alert.authoritiesNotified && (
          <Button variant="secondary" size="sm" leftIcon={<PhoneCall size={15} />} onClick={() => onAuthorities(alert)}>
            Log a manual call to authorities
          </Button>
        )}
      </div>

      <div className="sos-admin-card__bottom">
        <div className="sos-admin-card__timeline">
          <span className="field__label">
            <History size={14} /> Alert timeline
          </span>
          <ol className="sos-mini-timeline">
            {timeline.map((t) => (
              <li key={t.id}>
                <span className="sos-mini-timeline__dot" />
                <div>
                  <b>{t.label}</b>
                  {t.detail && <p>{t.detail}</p>}
                  <small>
                    {formatDate(t.at)} · {formatTime(t.at)}
                  </small>
                </div>
              </li>
            ))}
          </ol>
        </div>
        <div className="sos-admin-card__cta">
          {responder && (
            <div className="sos-admin-card__responder">
              <span className="sos-admin-card__responder-icon">
                <Radio size={16} />
              </span>
              <div>
                <b>{responder.name} acknowledged this alert</b>
                <small>
                  Acknowledged {timeAgo(alert.acknowledgedAt ?? alert.createdAt)}
                  {responder.distanceKm != null ? ` · ${responder.distanceKm} km away` : ''}
                </small>
              </div>
            </div>
          )}
          <Button variant="danger" size="lg" leftIcon={<CheckCircle2 size={17} />} onClick={() => onResolve(alert)}>
            Close alert with outcome
          </Button>
          <p className="sos-admin-card__fine">
            Only close an alert once the citizen is safe or a responder has handed over. Closing notifies the citizen in
            their app.
          </p>
        </div>
      </div>
    </article>
  );
}

export function AdminSosMonitor() {
  const pushToast = useToastStore((s) => s.push);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const resolveSos = useAppStore((s) => s.adminResolveSos);
  const markAuthorities = useAppStore((s) => s.adminMarkAuthorities);

  const [now, setNow] = useState(Date.now());
  const [resolveTarget, setResolveTarget] = useState<SosAlert | null>(null);
  const [resolveNote, setResolveNote] = useState('');
  const [resolveError, setResolveError] = useState<string | null>(null);
  const [resolveBusy, setResolveBusy] = useState(false);

  const [authTarget, setAuthTarget] = useState<SosAlert | null>(null);
  const [authNote, setAuthNote] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  const [historyFilter, setHistoryFilter] = useState<HistoryFilter>('all');

  const liveAlerts = useMemo(
    () =>
      sosAlerts
        .filter((a) => a.status === 'alerting' || a.status === 'acknowledged' || a.status === 'escalated')
        .slice()
        .sort((a, b) => {
          const rank: Record<string, number> = { alerting: 0, acknowledged: 1, escalated: 2 };
          if (a.status !== b.status) return (rank[a.status] ?? 3) - (rank[b.status] ?? 3);
          return new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime();
        }),
    [sosAlerts],
  );

  const hasLive = liveAlerts.length > 0;
  useEffect(() => {
    if (!hasLive) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [hasLive]);

  const closedAlerts = useMemo(
    () =>
      sosAlerts
        .filter((a) => a.status === 'resolved' || a.status === 'canceled' || a.status === 'expired')
        .filter((a) => (historyFilter === 'all' ? true : a.status === historyFilter))
        .slice()
        .sort(
          (a, b) =>
            new Date(b.resolvedAt ?? b.canceledAt ?? b.createdAt).getTime() -
            new Date(a.resolvedAt ?? a.canceledAt ?? a.createdAt).getTime(),
        ),
    [sosAlerts, historyFilter],
  );

  const counts = useMemo(() => {
    const active = sosAlerts.filter((a) => a.status === 'alerting' || a.status === 'escalated').length;
    const acknowledged = sosAlerts.filter((a) => a.status === 'acknowledged').length;
    const resolved = sosAlerts.filter((a) => a.status === 'resolved').length;
    const canceled = sosAlerts.filter((a) => a.status === 'canceled').length;
    const expired = sosAlerts.filter((a) => a.status === 'expired').length;
    const authorities = sosAlerts.filter((a) => a.authoritiesNotified).length;
    return { active, acknowledged, resolved, canceled, expired, authorities };
  }, [sosAlerts]);

  const openResolve = (alert: SosAlert) => {
    setResolveTarget(alert);
    setResolveNote('');
    setResolveError(null);
  };

  const submitResolve = async () => {
    if (!resolveTarget || resolveBusy) return;
    const note = resolveNote.trim();
    if (note.length < 3) {
      setResolveError('Describe the outcome in a few words so the record is complete.');
      return;
    }
    setResolveBusy(true);
    const target = resolveTarget;
    const res = await resolveSos(target.id, note);
    setResolveBusy(false);
    if (!res.ok) {
      setResolveError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast(
      `Alert closed. ${target.citizenName.split(' ')[0]} was notified${
        target.acknowledgedBy ? ' along with the volunteer who acknowledged' : ''
      }.`,
      'success',
    );
    setResolveTarget(null);
  };

  const openAuthorities = (alert: SosAlert) => {
    setAuthTarget(alert);
    setAuthNote('');
    setAuthError(null);
  };

  const submitAuthorities = async () => {
    if (!authTarget || authBusy) return;
    const note = authNote.trim();
    if (note.length < 6) {
      setAuthError('Add what you did and when, e.g. “Called 112 at 9:42 pm; police dispatched.”');
      return;
    }
    setAuthBusy(true);
    const res = await markAuthorities(authTarget.id, note);
    setAuthBusy(false);
    if (!res.ok) {
      setAuthError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast('Logged: authorities contacted manually. The citizen was notified of the escalation.', 'success');
    setAuthTarget(null);
  };

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Live operations"
        title="SOS monitor"
        lede="Every SOS raised in the neighbourhood, kept in sync with the HelpX backend. You see who was alerted, who acknowledged and what was shared. Closing an alert notifies the citizen."
        actions={
          <span className={cn('pill pill--lg', counts.active > 0 ? 'pill--coral' : 'pill--emerald')}>
            {counts.active > 0 ? <Siren size={15} /> : <ShieldCheck size={15} />}
            {counts.active > 0 ? `${counts.active} live · ${counts.acknowledged} acknowledged` : 'No live SOS alerts'}
          </span>
        }
      />

      <section className="sos-protocol">
        <span className="sos-protocol__icon">
          <ShieldCheck size={22} />
        </span>
        <div className="sos-protocol__copy">
          <b>HelpX never dispatches emergency services automatically</b>
          <p>
            The citizen always sees a one-tap <b>Call 112</b>, and nothing in this console contacts police, ambulance or
            fire services on its own. If you personally phone them, use <em>Log a manual call to authorities</em> on the
            alert so the record shows who called, when and what was said.
          </p>
        </div>
        <span className="sos-protocol__stamp">
          <ShieldAlert size={15} /> Human action only
        </span>
      </section>

      <section className="admin-stats-grid admin-stats-grid--5" aria-label="SOS counts">
        <AdminStat
          label="Live now"
          value={counts.active}
          hint={counts.active > 0 ? 'Waiting for a volunteer to acknowledge' : 'Nothing waiting'}
          icon={<Siren size={20} />}
          tone={counts.active > 0 ? 'coral' : 'emerald'}
        />
        <AdminStat
          label="Being handled"
          value={counts.acknowledged}
          hint="A volunteer has acknowledged"
          icon={<Radio size={20} />}
          tone="gold"
        />
        <AdminStat label="Resolved" value={counts.resolved} hint="Closed with an outcome note" icon={<CheckCircle2 size={20} />} tone="emerald" />
        <AdminStat
          label="Canceled by citizen"
          value={counts.canceled}
          hint={counts.expired > 0 ? `${counts.expired} expired automatically` : 'Citizen closed the alert'}
          icon={<PhoneCall size={20} />}
          tone="sky"
        />
        <AdminStat
          label="Authorities logged"
          value={counts.authorities}
          hint="Manual calls recorded by admins"
          icon={<PhoneCall size={20} />}
          tone="ink"
        />
      </section>

      {/* Live alerts */}
      <section className="admin-section">
        <div className="section-head">
          <div>
            <p className="eyebrow">Open alerts</p>
            <h2 className="section-title">Live &amp; in progress</h2>
          </div>
          <span className="section-head__aside">Refreshes on each sync · oldest unanswered first</span>
        </div>

        {liveAlerts.length === 0 ? (
          <EmptyState
            icon={<ShieldCheck size={26} />}
            tone="emerald"
            title="No live SOS alerts"
            body="When a citizen raises an SOS, it appears here after the next sync with the volunteers alerted and whether one has acknowledged."
          />
        ) : (
          <div className="sos-admin-list">
            {liveAlerts.map((a) => (
              <LiveSosCard key={a.id} alert={a} now={now} onResolve={openResolve} onAuthorities={openAuthorities} />
            ))}
          </div>
        )}
      </section>

      {/* History */}
      <section className="admin-card">
        <div className="admin-card__head">
          <div>
            <p className="eyebrow">Records</p>
            <h2 className="admin-card__title">Closed alerts</h2>
          </div>
          <Segmented<HistoryFilter>
            ariaLabel="Filter closed alerts"
            size="sm"
            value={historyFilter}
            onChange={setHistoryFilter}
            options={[
              { value: 'all', label: 'All', count: counts.resolved + counts.canceled + counts.expired },
              { value: 'resolved', label: 'Resolved', count: counts.resolved },
              { value: 'canceled', label: 'Canceled', count: counts.canceled },
              { value: 'expired', label: 'Expired', count: counts.expired },
            ]}
          />
        </div>

        {closedAlerts.length === 0 ? (
          <InlineNotice tone="neutral" icon={<History size={17} />}>
            No closed alerts in this view yet. Resolved, citizen-canceled and expired alerts are kept here for the record.
          </InlineNotice>
        ) : (
          <ul className="sos-history">
            {closedAlerts.map((a) => {
              const responder = a.recipients.find(
                (r) => r.status === 'acknowledged' || r.volunteerId === a.acknowledgedBy,
              );
              return (
                <li key={a.id} className={cn('sos-history__item', a.status !== 'resolved' && 'is-cancelled')}>
                  <span className={cn('sos-history__icon', a.status === 'resolved' ? 'is-resolved' : 'is-cancelled')}>
                    {a.status === 'resolved' ? <CheckCircle2 size={19} /> : <PhoneCall size={19} />}
                  </span>
                  <div className="sos-history__copy">
                    <div className="sos-history__title">
                      <b>
                        {a.citizenName} · {sosCategoryLabel(a.category)}
                      </b>
                      <span className={cn('pill', a.status === 'resolved' ? 'pill--emerald' : 'pill--neutral')}>
                        {a.status === 'resolved'
                          ? 'Resolved'
                          : a.status === 'canceled'
                            ? 'Canceled by citizen'
                            : 'Expired automatically'}
                      </span>
                      {a.authoritiesNotified && (
                        <span className="pill pill--gold">
                          <PhoneCall size={12} /> Authorities logged
                        </span>
                      )}
                    </div>
                    <p className="sos-history__outcome">
                      <b>Outcome:</b>{' '}
                      {a.status === 'resolved'
                        ? a.outcomeNote ||
                          'Outcome note was sent to the citizen’s notifications and kept in the admin action log.'
                        : a.status === 'canceled'
                          ? 'Closed by the citizen.'
                          : 'Expired automatically before it was resolved.'}
                    </p>
                    {a.authoritiesNotified && a.authoritiesNote && (
                      <p className="sos-history__outcome">
                        <b>Authorities:</b> {a.authoritiesNote}
                      </p>
                    )}
                    <small className="sos-history__meta">
                      {a.area} · raised {formatDate(a.createdAt)} {formatTime(a.createdAt)}
                      {a.resolvedAt ? ` · closed ${formatDate(a.resolvedAt)} ${formatTime(a.resolvedAt)}` : ''}
                      {a.canceledAt ? ` · canceled ${formatDate(a.canceledAt)} ${formatTime(a.canceledAt)}` : ''}
                      {responder
                        ? ` · responder ${responder.name}${
                            responder.distanceKm != null ? ` (${responder.distanceKm} km)` : ''
                          }`
                        : ' · no responder acknowledged'}
                    </small>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* Resolve modal */}
      <Modal
        open={Boolean(resolveTarget)}
        onClose={() => setResolveTarget(null)}
        size="md"
        eyebrow="Close SOS alert"
        title={resolveTarget ? `What was the outcome for ${resolveTarget.citizenName.split(' ')[0]}?` : ''}
        footer={
          <>
            <Button variant="ghost" onClick={() => setResolveTarget(null)} disabled={resolveBusy}>
              Keep alert open
            </Button>
            <Button
              variant="danger"
              loading={resolveBusy}
              leftIcon={!resolveBusy ? <CheckCircle2 size={16} /> : undefined}
              onClick={() => void submitResolve()}
            >
              Close alert &amp; notify citizen
            </Button>
          </>
        }
      >
        {resolveTarget && (
          <div className="resolve-form">
            <div className="resolve-summary">
              <SOSGlyph category={resolveTarget.category} size="sm" />
              <div>
                <b>
                  {resolveTarget.citizenName} · {sosCategoryLabel(resolveTarget.category)} · {resolveTarget.area}
                </b>
                <small>
                  Raised {timeAgo(resolveTarget.createdAt)} ·{' '}
                  {resolveTarget.acknowledgedBy
                    ? `acknowledged by ${resolveTarget.recipients.find((r) => r.volunteerId === resolveTarget.acknowledgedBy)?.name ?? 'a volunteer'}`
                    : 'no volunteer acknowledged'}
                </small>
              </div>
            </div>

            <Field
              label="Outcome note"
              hint="Sent in the citizen’s HelpX notification and kept in the admin action log. Be factual and kind."
              error={resolveError ?? undefined}
            >
              <Textarea
                rows={3}
                value={resolveNote}
                maxLength={260}
                onChange={(e) => {
                  setResolveNote(e.target.value);
                  setResolveError(null);
                }}
                placeholder="e.g. A volunteer stayed with the citizen until her sister arrived. Citizen confirmed she is safe."
              />
            </Field>

            <div className="preset-chips">
              {OUTCOME_PRESETS.map((p) => (
                <button
                  key={p}
                  type="button"
                  className={cn('preset-chip', resolveNote === p && 'is-active')}
                  onClick={() => {
                    setResolveNote(p);
                    setResolveError(null);
                  }}
                >
                  {p}
                </button>
              ))}
            </div>

            <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
              If you haven’t already confirmed the citizen is safe, call them first — or advise them to call{' '}
              {resolveTarget.officialEmergencyNumber || '112'}. Closing marks the alert resolved and notifies the citizen
              and any volunteer who acknowledged.
            </InlineNotice>
          </div>
        )}
      </Modal>

      {/* Authorities modal */}
      <Modal
        open={Boolean(authTarget)}
        onClose={() => setAuthTarget(null)}
        size="md"
        eyebrow="Manual record only"
        title="Log a call to emergency authorities"
        footer={
          <>
            <Button variant="ghost" onClick={() => setAuthTarget(null)} disabled={authBusy}>
              Cancel
            </Button>
            <Button
              loading={authBusy}
              leftIcon={!authBusy ? <PhoneCall size={16} /> : undefined}
              onClick={() => void submitAuthorities()}
            >
              Save manual log
            </Button>
          </>
        }
      >
        {authTarget && (
          <div className="resolve-form">
            <InlineNotice tone="warning" icon={<ShieldAlert size={18} />} title="This does not call anyone">
              HelpX cannot dispatch police, ambulance or fire services. Only save this after <b>you</b> have personally
              phoned them (e.g. dialled 112 from your phone) about this alert. The citizen is sent a notification that
              their SOS was escalated to HelpX support, including your note.
            </InlineNotice>

            <div className="resolve-summary">
              <SOSGlyph category={authTarget.category} size="sm" />
              <div>
                <b>
                  {authTarget.citizenName} · {sosCategoryLabel(authTarget.category)} · {authTarget.area}
                </b>
                <small>
                  {[authTarget.exactAddress, authTarget.citizenPhone].filter(Boolean).join(' · ') ||
                    'No exact address on record'}
                </small>
              </div>
            </div>

            <Field
              label="What did you do, and when?"
              hint="At least 6 characters. Example: “Called 112 at 9:42 pm from the control room; police patrol dispatched to the market gate.”"
              error={authError ?? undefined}
            >
              <Textarea
                rows={3}
                value={authNote}
                maxLength={260}
                onChange={(e) => {
                  setAuthNote(e.target.value);
                  setAuthError(null);
                }}
                placeholder="e.g. Called 112 at 9:42 pm; ambulance dispatched to A-18, Lodhi Colony."
              />
            </Field>

            <div className="preset-chips">
              {[
                'Called 112; ambulance dispatched to the address.',
                'Called 112; police patrol dispatched to the location.',
                'Called 112; fire brigade dispatched.',
                'Citizen confirmed they had already called 112; logged for records.',
              ].map((p) => (
                <button
                  key={p}
                  type="button"
                  className={cn('preset-chip', authNote === p && 'is-active')}
                  onClick={() => {
                    setAuthNote(p);
                    setAuthError(null);
                  }}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
