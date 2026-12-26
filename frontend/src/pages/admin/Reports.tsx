import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Flag,
  Gavel,
  Info,
  MessageSquareText,
  Scale,
  ShieldCheck,
  UserRound,
  Users,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Button, EmptyState, Field, InlineNotice, Modal, Segmented, Textarea } from '../../components/ui';
import { AdminHead, AdminStat } from './parts';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { Dispute, SafetyReport } from '../../types';

type Tab = 'reports' | 'disputes';
type View = 'open' | 'resolved' | 'all';

const DISPUTE_OUTCOMES: Array<{ value: NonNullable<Dispute['outcome']>; label: string; hint: string }> = [
  {
    value: 'complete_task',
    label: 'Task was completed',
    hint: 'The volunteer finished the work as agreed. Points are released and the dispute closed.',
  },
  {
    value: 'cancel_task',
    label: 'Cancel the task',
    hint: 'The task was not completed to an acceptable standard. It is cancelled without points.',
  },
  {
    value: 'reopen',
    label: 'Reopen for volunteers',
    hint: 'Send the request back to the neighbourhood feed so someone else can help.',
  },
];

export function AdminReports() {
  const pushToast = useToastStore((s) => s.push);
  const safetyReports = useAppStore((s) => s.safetyReports);
  const disputes = useAppStore((s) => s.disputes);
  const adminUsers = useAppStore((s) => s.adminUsers);
  const resolveReport = useAppStore((s) => s.adminResolveReport);
  const resolveDispute = useAppStore((s) => s.adminResolveDispute);

  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get('tab') === 'disputes' ? 'disputes' : 'reports';
  const [views, setViews] = useState<Record<Tab, View>>({ reports: 'open', disputes: 'open' });
  const view = views[tab];

  // Report resolution state
  const [reportTarget, setReportTarget] = useState<{ report: SafetyReport; decision: 'resolved' | 'dismissed' } | null>(null);
  const [reportNote, setReportNote] = useState('');
  const [reportError, setReportError] = useState<string | null>(null);
  const [suspendReported, setSuspendReported] = useState(false);

  // Dispute resolution state
  const [disputeTarget, setDisputeTarget] = useState<Dispute | null>(null);
  const [disputeOutcome, setDisputeOutcome] = useState<NonNullable<Dispute['outcome']>>('complete_task');
  const [disputeNote, setDisputeNote] = useState('');
  const [disputeError, setDisputeError] = useState<string | null>(null);

  const setTab = (next: Tab) => {
    const nextParams = new URLSearchParams(params);
    if (next === 'reports') nextParams.delete('tab');
    else nextParams.set('tab', 'disputes');
    setParams(nextParams, { replace: true });
    setViews((cur) => ({ ...cur, [next]: 'open' }));
  };

  const setView = (next: View) => setViews((cur) => ({ ...cur, [tab]: next }));

  const openReports = useMemo(() => safetyReports.filter((r) => r.status === 'open'), [safetyReports]);
  const openDisputes = useMemo(() => disputes.filter((d) => d.status === 'open'), [disputes]);

  const visibleReports = useMemo(() => {
    const list = safetyReports
      .filter((r) => (view === 'all' ? true : view === 'open' ? r.status === 'open' : r.status !== 'open'))
      .slice()
      .sort((a, b) => {
        if (a.status === 'open' && b.status !== 'open') return -1;
        if (b.status === 'open' && a.status !== 'open') return 1;
        return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
      });
    return list;
  }, [safetyReports, view]);

  const visibleDisputes = useMemo(() => {
    const list = disputes
      .filter((d) => (view === 'all' ? true : view === 'open' ? d.status === 'open' : d.status !== 'open'))
      .slice()
      .sort((a, b) => {
        if (a.status === 'open' && b.status !== 'open') return -1;
        if (b.status === 'open' && a.status !== 'open') return 1;
        return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
      });
    return list;
  }, [disputes, view]);

  const suspendCandidate = useMemo(() => {
    if (!reportTarget) return null;
    return (
      adminUsers.find(
        (u) =>
          u.name === reportTarget.report.reportedName &&
          u.role !== 'admin' &&
          u.role !== 'institution_reviewer' &&
          u.status === 'active',
      ) ?? null
    );
  }, [adminUsers, reportTarget]);

  const openReportModal = (report: SafetyReport, decision: 'resolved' | 'dismissed') => {
    setReportTarget({ report, decision });
    setReportNote('');
    setReportError(null);
    setSuspendReported(false);
  };

  const submitReport = () => {
    if (!reportTarget) return;
    const note = reportNote.trim();
    if (note.length < 3) {
      setReportError('Add a short resolution note (at least 3 characters).');
      return;
    }
    resolveReport(
      reportTarget.report.id,
      reportTarget.decision,
      note,
      reportTarget.decision === 'resolved' && suspendReported && Boolean(suspendCandidate),
    );
    const suspended = reportTarget.decision === 'resolved' && suspendReported && suspendCandidate;
    pushToast(
      reportTarget.decision === 'resolved'
        ? suspended
          ? `Report resolved and ${reportTarget.report.reportedName} suspended.`
          : `Report resolved. ${reportTarget.report.reporterName} has been notified.`
        : 'Report dismissed. The reporter has been told why.',
      reportTarget.decision === 'resolved' ? 'success' : 'info',
    );
    setReportTarget(null);
  };

  const openDisputeModal = (dispute: Dispute) => {
    setDisputeTarget(dispute);
    setDisputeOutcome('complete_task');
    setDisputeNote('');
    setDisputeError(null);
  };

  const submitDispute = () => {
    if (!disputeTarget) return;
    const note = disputeNote.trim();
    if (note.length < 3) {
      setDisputeError('Add a short explanation for the decision (at least 3 characters).');
      return;
    }
    resolveDispute(disputeTarget.id, disputeOutcome, note);
    pushToast('Dispute resolved. The decision is on the audit trail.', 'success');
    setDisputeTarget(null);
  };

  const outcomeLabel = (d: Dispute) =>
    d.outcome === 'complete_task' ? 'Task completed' : d.outcome === 'cancel_task' ? 'Task cancelled' : 'Reopened for volunteers';

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Trust & safety"
        title="Reports & disputes"
        lede="Safety reports come from citizens and volunteers about behaviour, privacy or cash requests. Disputes are task disagreements between a citizen and a volunteer. Both are triaged here, and every decision is logged."
        actions={
          <span className={cn('pill pill--lg', openReports.length + openDisputes.length > 0 ? 'pill--coral' : 'pill--emerald')}>
            <ShieldCheck size={15} />
            {openReports.length + openDisputes.length > 0
              ? `${openReports.length + openDisputes.length} open`
              : 'All clear'}
          </span>
        }
      />

      <section className="admin-stats-grid admin-stats-grid--4" aria-label="Case counts">
        <AdminStat
          label="Open safety reports"
          value={openReports.length}
          hint="Behaviour, privacy or safety concerns"
          icon={<Flag size={20} />}
          tone={openReports.length > 0 ? 'coral' : 'emerald'}
        />
        <AdminStat
          label="Open disputes"
          value={openDisputes.length}
          hint="Task completion disagreements"
          icon={<Scale size={20} />}
          tone={openDisputes.length > 0 ? 'gold' : 'emerald'}
        />
        <AdminStat
          label="Resolved this demo"
          value={safetyReports.filter((r) => r.status === 'resolved').length + disputes.filter((d) => d.status === 'resolved').length}
          hint="Closed with a note"
          icon={<CheckCircle2 size={20} />}
          tone="emerald"
        />
        <AdminStat
          label="Dismissed reports"
          value={safetyReports.filter((r) => r.status === 'dismissed').length}
          hint="Reviewed, no action needed"
          icon={<X size={20} />}
          tone="sky"
        />
      </section>

      <div className="admin-toolbar admin-toolbar--stack">
        <Segmented<Tab>
          ariaLabel="Case type"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'reports', label: 'Safety reports', count: openReports.length },
            { value: 'disputes', label: 'Disputes', count: openDisputes.length },
          ]}
        />
        <Segmented<View>
          ariaLabel="Case status"
          value={view}
          onChange={setView}
          options={[
            { value: 'open', label: 'Open', count: tab === 'reports' ? openReports.length : openDisputes.length },
            {
              value: 'resolved',
              label: 'Closed',
              count:
                tab === 'reports'
                  ? safetyReports.filter((r) => r.status !== 'open').length
                  : disputes.filter((d) => d.status !== 'open').length,
            },
            { value: 'all', label: 'All', count: tab === 'reports' ? safetyReports.length : disputes.length },
          ]}
        />
      </div>

      <InlineNotice tone={tab === 'reports' ? 'info' : 'neutral'} icon={tab === 'reports' ? <ShieldCheck size={17} /> : <Scale size={17} />}>
        {tab === 'reports'
          ? 'Reporters are never identified to the person they reported. Resolving a report notifies the reporter; suspending the reported account signs them out of the app immediately.'
          : 'A dispute decision closes the case and records the outcome. In this prototype the decision is logged in the audit trail; wiring it to the linked request is part of backend integration.'}
      </InlineNotice>

      {/* ── Reports ── */}
      {tab === 'reports' &&
        (visibleReports.length === 0 ? (
          <EmptyState
            icon={<Flag size={26} />}
            tone="emerald"
            title={view === 'open' ? 'No open safety reports' : 'Nothing in this view'}
            body={
              view === 'open'
                ? 'When a citizen or volunteer flags something, it lands here for triage. In this prototype you can flag a concern from an active task or completion screen.'
                : 'Resolved and dismissed reports will be kept here for your records.'
            }
            action={view !== 'open' ? <Button variant="secondary" onClick={() => setView('open')}>Back to open</Button> : undefined}
          />
        ) : (
          <div className="case-list">
            {visibleReports.map((r) => (
              <article key={r.id} className={cn('admin-card case-card', `case-card--${r.status}`)}>
                <div className="case-card__head">
                  <span className={cn('case-card__icon', r.status === 'open' ? 'is-open' : r.status === 'resolved' ? 'is-resolved' : 'is-dismissed')}>
                    {r.status === 'open' ? <Flag size={19} /> : r.status === 'resolved' ? <CheckCircle2 size={19} /> : <X size={19} />}
                  </span>
                  <div className="case-card__title">
                    <h2>{r.category}</h2>
                    <p>
                      Reported by <b>{r.reporterName}</b> ({r.reporterRole === 'citizen' ? 'Citizen' : 'Volunteer'}) about{' '}
                      <b>{r.reportedName}</b> · {timeAgo(r.createdAt)} ({formatDate(r.createdAt)})
                    </p>
                  </div>
                  <span className={cn('pill', r.status === 'open' ? 'pill--coral' : r.status === 'resolved' ? 'pill--emerald' : 'pill--neutral')}>
                    {r.status === 'open' ? 'Open' : r.status === 'resolved' ? 'Resolved' : 'Dismissed'}
                  </span>
                </div>

                <blockquote className="case-card__quote">“{r.description}”</blockquote>

                <div className="case-card__meta">
                  {r.requestTitle && (
                    <span className="meta-chip">
                      <MessageSquareText size={14} /> {r.requestTitle}
                    </span>
                  )}
                  {r.self && (
                    <span className="pill pill--violet">
                      <Users size={12} /> Raised in this demo session
                    </span>
                  )}
                  <span className="meta-chip meta-chip--soft">
                    <UserRound size={14} /> Reporter role: {r.reporterRole}
                  </span>
                </div>

                {r.status === 'open' ? (
                  <div className="case-card__actions">
                    <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => openReportModal(r, 'dismissed')}>
                      Dismiss
                    </Button>
                    <Button leftIcon={<CheckCircle2 size={16} />} onClick={() => openReportModal(r, 'resolved')}>
                      Resolve report
                    </Button>
                  </div>
                ) : (
                  r.resolutionNote && (
                    <div className={cn('case-resolution', r.status === 'resolved' ? 'is-resolved' : 'is-dismissed')}>
                      <b>{r.status === 'resolved' ? 'Resolution note' : 'Dismissal note'}</b>
                      <p>{r.resolutionNote}</p>
                    </div>
                  )
                )}
              </article>
            ))}
          </div>
        ))}

      {/* ── Disputes ── */}
      {tab === 'disputes' &&
        (visibleDisputes.length === 0 ? (
          <EmptyState
            icon={<Scale size={26} />}
            tone="emerald"
            title={view === 'open' ? 'No open disputes' : 'Nothing in this view'}
            body={
              view === 'open'
                ? 'Disputes appear here when a citizen or volunteer says a task wasn’t completed as agreed.'
                : 'Resolved disputes are kept here with the decision and reasoning.'
            }
            action={view !== 'open' ? <Button variant="secondary" onClick={() => setView('open')}>Back to open</Button> : undefined}
          />
        ) : (
          <div className="case-list">
            {visibleDisputes.map((d) => (
              <article key={d.id} className={cn('admin-card case-card', `case-card--${d.status}`)}>
                <div className="case-card__head">
                  <span className={cn('case-card__icon', d.status === 'open' ? 'is-open' : 'is-resolved')}>
                    {d.status === 'open' ? <Scale size={19} /> : <CheckCircle2 size={19} />}
                  </span>
                  <div className="case-card__title">
                    <h2>{d.requestTitle}</h2>
                    <p>
                      <b>{d.raisedBy}</b> ({d.raisedByRole === 'citizen' ? 'Citizen' : 'Volunteer'}) vs <b>{d.against}</b> ·{' '}
                      {timeAgo(d.createdAt)} ({formatDate(d.createdAt)})
                    </p>
                  </div>
                  <span className={cn('pill', d.status === 'open' ? 'pill--amber' : 'pill--emerald')}>
                    {d.status === 'open' ? 'Open' : 'Resolved'}
                  </span>
                </div>

                <blockquote className="case-card__quote">“{d.reason}”</blockquote>

                <div className="case-card__meta">
                  <span className="meta-chip">
                    <Gavel size={14} /> Dispute ID {d.id}
                  </span>
                  <span className="meta-chip meta-chip--soft">
                    <Info size={14} /> Linked request {d.requestId}
                  </span>
                </div>

                {d.status === 'open' ? (
                  <div className="case-card__actions">
                    <Button leftIcon={<Gavel size={16} />} onClick={() => openDisputeModal(d)}>
                      Resolve dispute
                    </Button>
                  </div>
                ) : (
                  <div className="case-resolution is-resolved">
                    <b>
                      Decision: {d.outcome ? outcomeLabel(d) : 'Closed'}
                    </b>
                    <p>{d.resolutionNote ?? 'No resolution note recorded.'}</p>
                  </div>
                )}
              </article>
            ))}
          </div>
        ))}

      {/* ── Report decision modal ── */}
      <Modal
        open={Boolean(reportTarget)}
        onClose={() => setReportTarget(null)}
        size="md"
        eyebrow={reportTarget?.decision === 'resolved' ? 'Resolve safety report' : 'Dismiss safety report'}
        title={
          reportTarget
            ? reportTarget.decision === 'resolved'
              ? `Resolve report about ${reportTarget.report.reportedName}?`
              : `Dismiss report against ${reportTarget.report.reportedName}?`
            : ''
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setReportTarget(null)}>
              Cancel
            </Button>
            {reportTarget?.decision === 'resolved' ? (
              <Button
                variant={suspendReported && suspendCandidate ? 'danger' : 'primary'}
                leftIcon={<CheckCircle2 size={16} />}
                onClick={submitReport}
              >
                {suspendReported && suspendCandidate ? 'Resolve & suspend account' : 'Resolve & notify reporter'}
              </Button>
            ) : (
              <Button variant="secondary" leftIcon={<X size={16} />} onClick={submitReport}>
                Dismiss &amp; notify reporter
              </Button>
            )}
          </>
        }
      >
        {reportTarget && (
          <div className="resolve-form">
            <div className="resolve-summary">
              <span className="case-card__icon is-open">
                <Flag size={18} />
              </span>
              <div>
                <b>
                  {reportTarget.report.category} · about {reportTarget.report.reportedName}
                </b>
                <small>
                  Reported by {reportTarget.report.reporterName} ({reportTarget.report.reporterRole}) · {timeAgo(reportTarget.report.createdAt)}
                </small>
              </div>
            </div>

            <blockquote className="case-card__quote">“{reportTarget.report.description}”</blockquote>

            {reportTarget.decision === 'resolved' && (
              <>
                {suspendCandidate ? (
                  <label className={cn('check-row', suspendReported && 'is-checked')}>
                    <input
                      type="checkbox"
                      checked={suspendReported}
                      onChange={(e) => setSuspendReported(e.target.checked)}
                    />
                    <span>
                      <b>Also suspend {suspendCandidate.name}’s account</b>
                      <small>
                        Signs them out immediately, hides them from matching and blocks SOS alerts. They can be restored
                        from Users once you’ve reviewed the case.
                      </small>
                    </span>
                  </label>
                ) : (
                  <InlineNotice tone="neutral" icon={<Info size={17} />}>
                    No active account matches “{reportTarget.report.reportedName}” in this demo, so only the report will be
                    resolved. You can manage accounts from Users.
                  </InlineNotice>
                )}
                <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
                  If this report suggests someone is in immediate danger, call 112 now. The reporter has already been
                  advised to do the same.
                </InlineNotice>
              </>
            )}

            <Field
              label={reportTarget.decision === 'resolved' ? 'Resolution note' : 'Why are you dismissing this report?'}
              hint="Shared with the reporter. Be specific and neutral — at least 3 characters."
              error={reportError ?? undefined}
            >
              <Textarea
                rows={3}
                maxLength={260}
                value={reportNote}
                onChange={(e) => {
                  setReportNote(e.target.value);
                  setReportError(null);
                }}
                placeholder={
                  reportTarget.decision === 'resolved'
                    ? 'e.g. Spoke to the volunteer and issued a formal warning. Cash requests are not tolerated; account flagged for follow-up.'
                    : 'e.g. Reviewed the task record and messages. No policy breach found; both parties were reminded of the no-cash rule.'
                }
              />
            </Field>

            {reportTarget.decision === 'resolved' && (
              <div className="preset-chips">
                {[
                  'Spoke to both parties and issued a formal warning. Account flagged for follow-up.',
                  'Safety concern upheld. Account suspended pending review.',
                  'Task record reviewed. No policy breach found, but both parties were reminded of the rules.',
                ].map((p) => (
                  <button
                    key={p}
                    type="button"
                    className={cn('preset-chip', reportNote === p && 'is-active')}
                    onClick={() => {
                      setReportNote(p);
                      setReportError(null);
                    }}
                  >
                    {p}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* ── Dispute decision modal ── */}
      <Modal
        open={Boolean(disputeTarget)}
        onClose={() => setDisputeTarget(null)}
        size="md"
        eyebrow="Resolve dispute"
        title={disputeTarget ? `“${disputeTarget.requestTitle}”` : ''}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDisputeTarget(null)}>
              Cancel
            </Button>
            <Button leftIcon={<Gavel size={16} />} onClick={submitDispute}>
              Record decision
            </Button>
          </>
        }
      >
        {disputeTarget && (
          <div className="resolve-form">
            <div className="resolve-summary">
              <span className="case-card__icon is-open">
                <Scale size={18} />
              </span>
              <div>
                <b>
                  {disputeTarget.raisedBy} ({disputeTarget.raisedByRole}) vs {disputeTarget.against}
                </b>
                <small>
                  Raised {timeAgo(disputeTarget.createdAt)} · {formatDate(disputeTarget.createdAt)}
                </small>
              </div>
            </div>
            <blockquote className="case-card__quote">“{disputeTarget.reason}”</blockquote>

            <div className="outcome-picker" role="radiogroup" aria-label="Dispute outcome">
              {DISPUTE_OUTCOMES.map((o) => {
                const active = disputeOutcome === o.value;
                return (
                  <button
                    key={o.value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className={cn('outcome-option', active && 'is-active')}
                    onClick={() => setDisputeOutcome(o.value)}
                  >
                    <span className="outcome-option__radio" aria-hidden>
                      {active && <span />}
                    </span>
                    <span className="outcome-option__copy">
                      <b>{o.label}</b>
                      <small>{o.hint}</small>
                    </span>
                  </button>
                );
              })}
            </div>

            <Field
              label="Reasoning for the decision"
              hint="Saved on the dispute and audit trail. At least 3 characters."
              error={disputeError ?? undefined}
            >
              <Textarea
                rows={3}
                maxLength={260}
                value={disputeNote}
                onChange={(e) => {
                  setDisputeNote(e.target.value);
                  setDisputeError(null);
                }}
                placeholder="e.g. The citizen confirmed the shelf was mounted but uneven. Volunteer returned the next morning to fix it."
              />
            </Field>
            <p className="modal-fine">
              <Info size={13} /> Both parties can see the outcome and this note in their app once the backend is wired.
              In this prototype the decision is recorded on the dispute and the audit trail.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
