import { useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  CalendarClock,
  Check,
  CheckCircle2,
  Clock,
  Flag,
  HeartHandshake,
  Info,
  MapPin,
  MessageSquareText,
  Phone,
  PlayCircle,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Star,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { getCategory } from '../../data/catalog';
import { Avatar, Button, EmptyState, Field, InlineNotice, Modal, Select, Textarea } from '../../components/ui';
import { StatusTimeline, type TimelineStep } from '../../components/StatusTimeline';
import { CategoryGlyph, PriorityBadge, StatusBadge } from '../../components/glyphs';
import { AreaMap } from '../../components/MapPicker';
import { cn, formatDate, formatTime, telHref, timeAgo } from '../../lib/utils';

export function CitizenActiveTask() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const request = useAppStore((s) => s.requests.find((r) => r.id === id));
  const cancelRequest = useAppStore((s) => s.cancelCitizenRequest);
  const reportConcern = useAppStore((s) => s.reportConcern);

  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');
  const [reportOpen, setReportOpen] = useState(false);
  const [reportCategory, setReportCategory] = useState('Safety concern');
  const [reportDetail, setReportDetail] = useState('');
  const [reportSent, setReportSent] = useState(false);

  if (!request) {
    return (
      <EmptyState
        icon={<HeartHandshake size={26} />}
        title="Task not found"
        body="We couldn’t find this request in your workspace."
        action={<Button onClick={() => navigate('/citizen/home')}>Back to home</Button>}
      />
    );
  }
  if (request.status === 'open' || request.status === 'offers') {
    return <Navigate to={`/citizen/requests/${request.id}/offers`} replace />;
  }
  if (request.status === 'completed') {
    return <Navigate to={`/citizen/requests/${request.id}/complete`} replace />;
  }

  const def = getCategory(request.category);
  const volunteer = request.volunteer;
  const vFirst = volunteer?.name.split(' ')[0] ?? 'Your volunteer';

  const order: Record<string, number> = {
    assigned: 0,
    in_progress: 1,
    awaiting_confirmation: 2,
    completed: 3,
  };
  const stepIndex = order[request.status] ?? 0;
  const steps: TimelineStep[] = [
    {
      label: 'Confirmed',
      detail: `${vFirst} accepted`,
      at: request.timeline.find((e) => e.label.includes('confirmed'))?.at ?? request.createdAt,
      state: 'done',
    },
    { label: 'On the way', detail: 'Volunteer started', state: stepIndex > 0 ? 'done' : 'current', at: request.timeline.find((e) => e.label.includes('started'))?.at },
    { label: 'Work finished', detail: 'Proof / note added', state: stepIndex > 1 ? 'done' : stepIndex === 1 ? 'current' : 'upcoming', at: request.timeline.find((e) => e.label.includes('finished'))?.at },
    { label: 'You confirm', detail: 'Then leave feedback', state: stepIndex > 2 ? 'done' : stepIndex === 2 ? 'current' : 'upcoming' },
  ];
  // First step is done when assigned; adjust "current" markers
  if (request.status === 'assigned') {
    steps[0] = { ...steps[0], state: 'current' };
  } else {
    steps[0] = { ...steps[0], state: 'done' };
  }

  const cancelled = request.status === 'cancelled';
  const latestEvent = request.timeline[request.timeline.length - 1];

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/home')}>
            <ArrowLeft size={15} /> Home
          </button>
          <p className="eyebrow">Active task</p>
          <h1 className="page-title">{request.title}</h1>
          <p className="page-lede">
            {cancelled
              ? 'This request was cancelled.'
              : request.status === 'awaiting_confirmation'
                ? `${vFirst} marked the work as finished. Review it and confirm when you’re ready.`
                : request.status === 'in_progress'
                  ? `${vFirst} is on the way to you. You’re in control — call or message any time.`
                  : 'Your volunteer has been confirmed. They can now see your address and phone number — and nobody else can.'}
          </p>
        </div>
        <StatusBadge status={request.status} />
      </header>

      {cancelled && (
        <section className="card card--rejected">
          <div className="pending-hero pending-hero--rose">
            <span className="pending-hero__seal">
              <X size={30} />
            </span>
            <div>
              <p className="eyebrow">Cancelled</p>
              <h2>This request is no longer active</h2>
              <p>{request.cancelledReason ?? 'You cancelled this request.'} No volunteer will visit for it.</p>
            </div>
          </div>
          <div className="card__actions">
            <Button leftIcon={<RotateCcw size={16} />} onClick={() => navigate('/citizen/requests/new')}>
              Ask for help again
            </Button>
            <Button variant="ghost" onClick={() => navigate('/citizen/home')}>
              Back to home
            </Button>
          </div>
        </section>
      )}

      {!cancelled && (
        <>
          {/* status + timeline */}
          <section className="card task-progress">
            <div className="task-progress__top">
              <div>
                <p className="eyebrow">Live progress</p>
                <h2 className="card__title">Where things stand</h2>
              </div>
              <span className="task-progress__updated">
                <Clock size={14} /> Updated {timeAgo(latestEvent.at)}
              </span>
            </div>
            <StatusTimeline steps={steps} variant="horizontal" />
          </section>

          {request.status === 'awaiting_confirmation' && (
            <section className="task-finish-banner">
              <span className="task-finish-banner__icon">
                <CheckCircle2 size={24} />
              </span>
              <div>
                <p className="eyebrow">Over to you</p>
                <h2>{vFirst} says the task is finished</h2>
                <p>
                  {request.photoProofConsent
                    ? 'A completion photo was added. Take a look, then confirm the help was completed or flag a concern.'
                    : 'You chose not to have photos taken, so a short written note was left instead. Confirm when you’re happy.'}
                </p>
              </div>
              <Button variant="gold" size="lg" rightIcon={<ArrowRight size={17} />} onClick={() => navigate(`/citizen/requests/${request.id}/complete`)}>
                Review &amp; confirm
              </Button>
            </section>
          )}

          <div className="task-grid">
            <div className="task-grid__main">
              {/* Volunteer card */}
              {volunteer && (
                <section className="card vol-card">
                  <div className="card__head">
                    <div>
                      <p className="eyebrow">Your confirmed volunteer</p>
                      <h2 className="card__title">Who’s coming</h2>
                    </div>
                    <span className="pill pill--emerald">
                      <ShieldCheck size={13} /> Details shared with them only
                    </span>
                  </div>
                  <div className="vol-card__top">
                    <Avatar name={volunteer.name} initials={volunteer.initials} color={volunteer.color} size="xl" />
                    <div className="vol-card__id">
                      <h3>{volunteer.name}</h3>
                      <span className="vol-card__code">
                        <BadgeCheck size={15} /> Verified volunteer · {volunteer.code}
                      </span>
                      <div className="vol-card__meta">
                        <span>
                          <Star size={14} fill="currentColor" /> <b>{volunteer.rating}</b> · {volunteer.tasksCompleted} tasks
                        </span>
                        {volunteer.distanceKm != null && (
                          <span>
                            <MapPin size={14} /> {volunteer.distanceKm} km from you
                          </span>
                        )}
                        <span>
                          {volunteer.accountType === 'adult' ? 'Adult volunteer' : 'Student volunteer'}
                          {volunteer.languages && volunteer.languages.length > 0 ? ` · ${volunteer.languages.join(', ')}` : ''}
                        </span>
                      </div>
                    </div>
                  </div>
                  {volunteer.bio && <p className="vol-card__bio">{volunteer.bio}</p>}
                  <div className="vol-card__skills">
                    {volunteer.skills.map((s) => (
                      <span key={s} className="skill-chip">
                        {s}
                      </span>
                    ))}
                  </div>
                  <div className="vol-card__contact">
                    <a
                      href={telHref(volunteer.id === 'v-meera' ? '+91 98100 77045' : volunteer.id === 'v-kabir' ? '+91 98100 66231' : '+91 98100 00000')}
                      className="contact-tile"
                      onClick={() => pushToast(`Calling ${volunteer.name}… (demo — no call is placed)`, 'info')}
                    >
                      <span className="contact-tile__icon">
                        <Phone size={18} />
                      </span>
                      <span>
                        <small>Call {vFirst}</small>
                        <b>
                          {volunteer.id === 'v-meera' ? '+91 98100 77045' : volunteer.id === 'v-kabir' ? '+91 98100 66231' : '+91 98100 00000'}
                        </b>
                      </span>
                    </a>
                    <Link to="/citizen/notifications" className="contact-tile">
                      <span className="contact-tile__icon contact-tile__icon--soft">
                        <MessageSquareText size={18} />
                      </span>
                      <span>
                        <small>Updates</small>
                        <b>See task notifications</b>
                      </span>
                    </Link>
                  </div>
                  <p className="vol-card__privacy">
                    <ShieldCheck size={14} /> {volunteer.name} can see your exact address and phone number because you
                    confirmed them. They cannot see your ID documents.
                  </p>
                </section>
              )}

              {/* Request details */}
              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">The request</p>
                    <h2 className="card__title">What you asked for</h2>
                  </div>
                  <PriorityBadge priority={request.priority} />
                </div>
                <div className="task-req-strip">
                  <CategoryGlyph category={request.category} size="lg" />
                  <div>
                    <b>{def.label}</b>
                    <small>
                      Posted {formatDate(request.createdAt)} at {formatTime(request.createdAt)} · {request.scheduledFor ? `Scheduled ${new Date(request.scheduledFor).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}` : 'As soon as possible'}
                    </small>
                  </div>
                  <span className="points-pill">+{request.pointsValue} pts</span>
                </div>
                <p className="task-desc">{request.description}</p>
                <div className="task-address">
                  <span className="task-address__icon">
                    <MapPin size={18} />
                  </span>
                  <div>
                    <small>Your address · shared only with {volunteer ? vFirst : 'your confirmed volunteer'}</small>
                    <b>{request.exactAddress}</b>
                    <span>{request.area}, New Delhi</span>
                  </div>
                  <div className="task-address__map">
                    <AreaMap lat={request.lat} lng={request.lng} showLabels={false} />
                  </div>
                </div>
                <div className="task-chips">
                  <span className="meta-chip">
                    {request.photoProofConsent ? 'Photo proof allowed · no faces' : 'Photo proof not requested · note only'}
                  </span>
                  {(request.ai?.skills?.length ? request.ai.skills : def.skills).map((s) => (
                    <span key={s} className="skill-chip">
                      {s}
                    </span>
                  ))}
                </div>
              </section>

              {/* Activity log */}
              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">Activity</p>
                    <h2 className="card__title">Everything that happened</h2>
                  </div>
                </div>
                <ol className="activity-log">
                  {request.timeline
                    .slice()
                    .reverse()
                    .map((e) => (
                      <li key={e.id}>
                        <span className={cn('activity-log__dot', `activity-log__dot--${e.actor}`)} />
                        <div>
                          <b>{e.label}</b>
                          {e.detail && <p>{e.detail}</p>}
                          <small>
                            {formatDate(e.at)} · {formatTime(e.at)} · {e.actor === 'citizen' ? 'You' : e.actor === 'volunteer' ? volunteer?.name.split(' ')[0] ?? 'Volunteer' : e.actor === 'admin' ? 'HelpX team' : 'HelpX'}
                          </small>
                        </div>
                      </li>
                    ))}
                </ol>
              </section>
            </div>

            <aside className="task-grid__side">
              <section className="card side-card">
                <h3 className="card__title">Your safety, throughout</h3>
                <ul className="check-list check-list--compact">
                  <li>
                    <CheckCircle2 size={16} /> Only {vFirst} sees your address and number
                  </li>
                  <li>
                    <CheckCircle2 size={16} /> You confirm completion before points are awarded
                  </li>
                  <li>
                    <CheckCircle2 size={16} /> {request.photoProofConsent ? 'Photos must never include faces — and you can flag any photo' : 'No photos were requested or permitted for this task'}
                  </li>
                  <li>
                    <CheckCircle2 size={16} /> Report any concern and the safety team reviews it
                  </li>
                </ul>
                <div className="side-card__actions">
                  <Button variant="secondary" block leftIcon={<Flag size={16} />} onClick={() => { setReportOpen(true); setReportSent(false); }}>
                    Report a concern
                  </Button>
                  {['open', 'offers', 'assigned'].includes(request.status) && (
                    <Button variant="ghost" block leftIcon={<X size={16} />} onClick={() => setCancelOpen(true)}>
                      Cancel request
                    </Button>
                  )}
                </div>
                <p className="side-card__fine">
                  <Info size={13} /> In an emergency, call 112. For an active SOS, open it from the top of the app.
                </p>
              </section>

              <section className="card side-card side-card--sos">
                <div className="side-card__sos-head">
                  <span className="side-card__sos-icon">
                    <AlertTriangle size={18} />
                  </span>
                  <h3 className="card__title">Feeling unsafe right now?</h3>
                </div>
                <p>Call 112 first. You can also raise an SOS to alert adult volunteers near you.</p>
                <Link to="/citizen/sos" className="btn btn--danger btn--md btn--block">
                  <span className="btn__icon">
                    <Phone size={17} />
                  </span>
                  <span className="btn__label">Open SOS &amp; Call 112</span>
                </Link>
              </section>

              <section className="card side-card side-card--tip">
                <span className="side-card__tip-icon">
                  <CalendarClock size={17} />
                </span>
                <div>
                  <b>What happens after completion</b>
                  <p>You confirm, rate {vFirst} and can add a note. A safety flag skips the bonus and goes straight to our team.</p>
                </div>
              </section>
            </aside>
          </div>
        </>
      )}

      {/* Cancel modal */}
      <Modal
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancel this request?"
        eyebrow="Let your volunteer know"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCancelOpen(false)}>
              Keep request
            </Button>
            <Button
              variant="danger"
              disabled={cancelReason.trim().length < 3}
              onClick={() => {
                cancelRequest(request.id, cancelReason);
                setCancelOpen(false);
                pushToast('Request cancelled. Your volunteer has been told.', 'info');
              }}
            >
              Cancel request
            </Button>
          </>
        }
      >
        <Field label="Add a short reason" hint="Shared with your volunteer so they don’t make the trip.">
          <Textarea rows={3} value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="e.g. Something came up and I no longer need help today." />
        </Field>
        <p className="modal-fine">
          <Info size={13} /> Frequent last-minute cancellations are visible to the safety team.
        </p>
      </Modal>

      {/* Report modal */}
      <Modal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        title="Report a concern"
        eyebrow="Safety team"
        size="md"
        footer={
          reportSent ? (
            <Button onClick={() => setReportOpen(false)}>Close</Button>
          ) : (
            <>
              <Button variant="ghost" onClick={() => setReportOpen(false)}>
                Not now
              </Button>
              <Button
                variant="danger"
                disabled={reportDetail.trim().length < 10}
                onClick={() => {
                  reportConcern({
                    reporterRole: 'citizen',
                    reportedName: volunteer?.name ?? 'Assigned volunteer',
                    category: reportCategory,
                    description: reportDetail,
                    requestId: request.id,
                    requestTitle: request.title,
                  });
                  setReportSent(true);
                  pushToast('Report received. The safety team will review it.', 'success');
                }}
              >
                Send report
              </Button>
            </>
          )
        }
      >
        {reportSent ? (
          <div className="report-sent">
            <span className="report-sent__icon">
              <CheckCircle2 size={26} />
            </span>
            <h3>Thank you for telling us</h3>
            <p>
              This report is now in the admin safety queue with a timestamp and the task details. If you’re in
              immediate danger, please call 112.
            </p>
          </div>
        ) : (
          <div className="report-form">
            <p className="report-form__lead">
              {volunteer ? `Reporting about ${volunteer.name} on “${request.title}”.` : `Reporting about “${request.title}”.`}{' '}
              The admin team sees this report; {volunteer?.name.split(' ')[0] ?? 'the volunteer'} is not told who reported.
            </p>
            <Field label="What’s this about?">
              <Select value={reportCategory} onChange={(e) => setReportCategory(e.target.value)}>
                {['Safety concern', 'Unsafe behaviour', 'Privacy concern', 'Task not completed', 'Something else'].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Tell us what happened" hint="At least 10 characters. Include what you expected instead.">
              <Textarea rows={4} value={reportDetail} onChange={(e) => setReportDetail(e.target.value)} placeholder="Describe the concern in your own words…" />
            </Field>
            <InlineNotice tone="warning" icon={<AlertTriangle size={16} />}>
              If you are in immediate danger, close this and call 112.
            </InlineNotice>
          </div>
        )}
      </Modal>
    </div>
  );
}
