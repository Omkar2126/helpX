import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  BadgeCheck,
  Building2,
  Check,
  CheckCircle2,
  Clock,
  FileCheck2,
  FileText,
  GraduationCap,
  Phone,
  Search,
  ShieldCheck,
  UserRound,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Button, EmptyState, Field, InlineNotice, Input, Modal, Segmented, Textarea } from '../../components/ui';
import { AdminHead } from './parts';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { VerificationApplication } from '../../types';

type Tab = 'pending' | 'approved' | 'rejected' | 'all';

const KIND_META: Record<VerificationApplication['kind'], { label: string; tone: string; icon: typeof UserRound }> = {
  citizen: { label: 'Citizen', tone: 'sky', icon: UserRound },
  volunteer_adult: { label: 'Adult volunteer', tone: 'emerald', icon: ShieldCheck },
  volunteer_student: { label: 'Student volunteer', tone: 'violet', icon: GraduationCap },
};

const STATUS_META: Record<VerificationApplication['status'], { label: string; pill: string }> = {
  pending: { label: 'Pending review', pill: 'pill--amber' },
  resubmission_requested: { label: 'Resubmission requested', pill: 'pill--amber' },
  approved: { label: 'Approved', pill: 'pill--emerald' },
  rejected: { label: 'Rejected', pill: 'pill--coral' },
  revoked: { label: 'Revoked', pill: 'pill--coral' },
  expired: { label: 'Expired', pill: 'pill--neutral' },
};

export function AdminVerificationQueue() {
  const pushToast = useToastStore((s) => s.push);
  const queue = useAppStore((s) => s.verificationQueue);
  const decide = useAppStore((s) => s.adminDecideVerification);

  const [tab, setTab] = useState<Tab>('pending');
  const [query, setQuery] = useState('');
  const [reviewing, setReviewing] = useState<{ app: VerificationApplication; decision: 'approved' | 'rejected' } | null>(null);
  const [note, setNote] = useState('');

  const counts = useMemo(
    () => ({
      pending: queue.filter((a) => a.status === 'pending').length,
      approved: queue.filter((a) => a.status === 'approved').length,
      rejected: queue.filter((a) => a.status === 'rejected').length,
      all: queue.length,
    }),
    [queue],
  );

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return queue
      .filter((a) => (tab === 'all' ? true : a.status === tab))
      .filter((a) =>
        q
          ? `${a.applicantName} ${a.institution} ${a.documentType} ${a.applicantPhone}`.toLowerCase().includes(q)
          : true,
      )
      .slice()
      .sort((a, b) => {
        if (a.status === 'pending' && b.status !== 'pending') return -1;
        if (b.status === 'pending' && a.status !== 'pending') return 1;
        return new Date(b.submittedAt).getTime() - new Date(a.submittedAt).getTime();
      });
  }, [queue, tab, query]);

  const openReview = (app: VerificationApplication, decision: 'approved' | 'rejected') => {
    setReviewing({ app, decision });
    setNote('');
  };

  const submitReview = () => {
    if (!reviewing) return;
    const trimmed = note.trim();
    if (reviewing.decision === 'rejected' && trimmed.length < 8) return;
    decide(reviewing.app.id, reviewing.decision, trimmed);
    pushToast(
      reviewing.decision === 'approved'
        ? `${reviewing.app.applicantName} approved. They’ve been notified in their app.`
        : `${reviewing.app.applicantName} rejected. The reason has been sent to them.`,
      reviewing.decision === 'approved' ? 'success' : 'info',
    );
    setReviewing(null);
  };

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Trust & safety"
        title="Verification queue"
        lede="Check identity documents and institution references before a citizen or volunteer can request or offer help. Every decision is written to the audit trail and reflected in the applicant’s app immediately."
        actions={
          <span className="pill pill--amber pill--lg">
            <Clock size={15} /> {counts.pending} pending
          </span>
        }
      />

      <div className="admin-toolbar">
        <Segmented<Tab>
          ariaLabel="Verification status"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'pending', label: 'Pending', count: counts.pending },
            { value: 'approved', label: 'Approved', count: counts.approved },
            { value: 'rejected', label: 'Rejected', count: counts.rejected },
            { value: 'all', label: 'All', count: counts.all },
          ]}
        />
        <div className="input-wrap admin-toolbar__search">
          <Search size={16} className="input-wrap__icon" />
          <Input
            className="input--with-icon"
            placeholder="Search by name, phone or institution…"
            aria-label="Search verification applications"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <InlineNotice tone="info" icon={<ShieldCheck size={17} />} title="Working the queue in this prototype">
        Decisions write straight back to the citizen and volunteer apps. Pending self-applications can also be moved with
        the state preview on the applicant’s verification page.
      </InlineNotice>

      {list.length === 0 ? (
        <EmptyState
          icon={tab === 'pending' ? <CheckCircle2 size={26} /> : <FileCheck2 size={26} />}
          title={tab === 'pending' ? 'Queue clear — lovely work' : 'Nothing here yet'}
          body={
            tab === 'pending'
              ? 'There are no verification applications waiting. New submissions will land here for review.'
              : query
                ? 'No applications match that search. Try a different name or clear the search.'
                : 'Applications will appear here once applicants reach this stage.'
          }
          action={
            query ? (
              <Button variant="secondary" onClick={() => setQuery('')}>
                Clear search
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="verify-list">
          {list.map((app) => {
            const kind = KIND_META[app.kind];
            const status = STATUS_META[app.status];
            const KindIcon = kind.icon;
            return (
              <article key={app.id} className={cn('admin-card verify-card', `verify-card--${app.status}`)}>
                <div className="verify-card__head">
                  <span className={cn('verify-card__avatar', `verify-card__avatar--${kind.tone}`)}>
                    {app.applicantName
                      .split(/\s+/)
                      .map((p) => p[0])
                      .slice(0, 2)
                      .join('')
                      .toUpperCase()}
                  </span>
                  <div className="verify-card__title">
                    <div className="verify-card__name-row">
                      <h2>{app.applicantName}</h2>
                      {app.selfRole && (
                        <span className="pill pill--violet">
                          Demo account · {app.selfRole === 'citizen' ? 'Citizen app' : 'Volunteer app'}
                        </span>
                      )}
                    </div>
                    <p>
                      <span className={cn('pill', `pill--${kind.tone}`)}>
                        <KindIcon size={13} /> {kind.label}
                      </span>
                      <span className={cn('pill', status.pill)}>{status.label}</span>
                      <span className="verify-card__submitted">
                        <Clock size={13} /> Submitted {timeAgo(app.submittedAt)} · {formatDate(app.submittedAt)}
                      </span>
                    </p>
                  </div>
                </div>

                <div className="verify-card__grid">
                  <div className="verify-card__block">
                    <span className="field__label">
                      <Phone size={14} /> Contact
                    </span>
                    <b>{app.applicantPhone}</b>
                    <small>Validate by calling or matching the number on the document.</small>
                  </div>
                  <div className="verify-card__block">
                    <span className="field__label">
                      <Building2 size={14} /> Institution / centre
                    </span>
                    <b>{app.institution}</b>
                    <small>{app.kind === 'citizen' ? 'Identity check point' : 'Reference for the volunteer'}</small>
                  </div>
                  <div className="verify-card__block">
                    <span className="field__label">
                      <FileCheck2 size={14} /> Document type
                    </span>
                    <b>{app.documentType}</b>
                    <small>
                      {app.guardianConsent
                        ? 'Guardian consent recorded for student volunteer.'
                        : app.kind === 'volunteer_student'
                          ? 'Guardian consent missing — follow up before approving.'
                          : 'No guardian consent required.'}
                    </small>
                  </div>
                </div>

                <div className="verify-card__docs">
                  <span className="field__label">
                    <FileText size={14} /> Submitted documents
                  </span>
                  <div className="tag-wrap">
                    {app.documents.map((d) => (
                      <span key={d.id} className="doc-chip">
                        <FileText size={13} /> {d.fileName ?? d.documentType}
                      </span>
                    ))}
                  </div>
                </div>

                {app.note && (
                  <blockquote className="verify-card__note">
                    <b>Applicant note</b>
                    {app.note}
                  </blockquote>
                )}

                {app.kind === 'volunteer_student' && (
                  <InlineNotice
                    tone={app.guardianConsent ? 'info' : 'warning'}
                    icon={<GraduationCap size={17} />}
                    title={app.guardianConsent ? 'Student volunteer · guardian consent on file' : 'Guardian consent required'}
                  >
                    Student volunteers are only approved for everyday requests. They never receive SOS alerts or appear on
                    leaderboards, and no age is shown to citizens.
                  </InlineNotice>
                )}

                {app.status === 'pending' ? (
                  <div className="verify-card__actions">
                    <Button variant="danger-soft" leftIcon={<X size={16} />} onClick={() => openReview(app, 'rejected')}>
                      Reject
                    </Button>
                    <Button leftIcon={<Check size={17} />} onClick={() => openReview(app, 'approved')}>
                      Approve {app.kind === 'citizen' ? 'identity' : 'volunteer'}
                    </Button>
                  </div>
                ) : (
                  <div className={cn('verify-decision', app.status === 'approved' ? 'is-approved' : 'is-rejected')}>
                    <span className="verify-decision__icon">
                      {app.status === 'approved' ? <BadgeCheck size={18} /> : <AlertTriangle size={18} />}
                    </span>
                    <div>
                      <b>
                        {app.status === 'approved' ? 'Approved' : 'Rejected'}
                        {app.volunteerCode ? ` · Volunteer ID ${app.volunteerCode}` : ''}
                      </b>
                      <p>{app.decisionNote ?? 'No decision note recorded.'}</p>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      {/* Decision modal */}
      <Modal
        open={Boolean(reviewing)}
        onClose={() => setReviewing(null)}
        size="md"
        eyebrow={reviewing?.decision === 'approved' ? 'Approve application' : 'Reject application'}
        title={
          reviewing
            ? reviewing.decision === 'approved'
              ? `Approve ${reviewing.app.applicantName}?`
              : `Reject ${reviewing.app.applicantName}’s application?`
            : ''
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setReviewing(null)}>
              Cancel
            </Button>
            {reviewing?.decision === 'approved' ? (
              <Button leftIcon={<Check size={17} />} onClick={submitReview}>
                Approve &amp; notify
              </Button>
            ) : (
              <Button
                variant="danger"
                leftIcon={<X size={16} />}
                disabled={note.trim().length < 8}
                onClick={submitReview}
              >
                Reject with reason
              </Button>
            )}
          </>
        }
      >
        {reviewing && (
          <div className="review-form">
            <div className="review-summary">
              <div>
                <span>Applicant</span>
                <b>{reviewing.app.applicantName}</b>
              </div>
              <div>
                <span>Applying as</span>
                <b>{KIND_META[reviewing.app.kind].label}</b>
              </div>
              <div>
                <span>Institution</span>
                <b>{reviewing.app.institution}</b>
              </div>
              <div>
                <span>Documents</span>
                <b>{reviewing.app.documents.join(', ')}</b>
              </div>
            </div>

            {reviewing.decision === 'approved' ? (
              <>
                <InlineNotice tone="success" icon={<ShieldCheck size={17} />}>
                  {reviewing.app.kind === 'citizen'
                    ? 'Approving lets this citizen request help from verified volunteers nearby.'
                    : `Approving sends the applicant their volunteer ID and opens requests and certificate earning.${
                        reviewing.app.kind === 'volunteer_adult'
                          ? ' Adult volunteers can also opt in to SOS alerts.'
                          : ' Student volunteers are restricted to everyday requests.'
                      }`}
                </InlineNotice>
                <Field
                  label="Approval note"
                  optional
                  hint="Shown to the applicant in their verification page. Leave blank to use the standard confirmation."
                  htmlFor="verify-note"
                >
                  <Textarea
                    id="verify-note"
                    rows={3}
                    maxLength={240}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. Documents clear and centre confirmed in person."
                  />
                </Field>
              </>
            ) : (
              <>
                <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
                  Rejecting lets the applicant re-submit with clearer documents. Give a specific, kind reason so they know
                  exactly what to fix.
                </InlineNotice>
                <Field
                  label="Reason for rejection"
                  htmlFor="verify-note"
                  hint="At least 8 characters. Sent to the applicant and stored on the application."
                  error={note.trim().length > 0 && note.trim().length < 8 ? 'Add a little more detail (at least 8 characters).' : undefined}
                >
                  <Textarea
                    id="verify-note"
                    rows={3}
                    maxLength={240}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. The uploaded Aadhaar photo is blurred. Please re-upload a clear photo of the original document."
                  />
                </Field>
              </>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
