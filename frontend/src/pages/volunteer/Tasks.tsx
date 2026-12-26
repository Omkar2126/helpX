import { useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Camera,
  Check,
  CheckCircle2,
  Clock,
  FileText,
  Flag,
  HeartHandshake,
  ImageOff,
  Info,
  Leaf,
  Lock,
  MapPin,
  MessageSquareText,
  Phone,
  PlayCircle,
  Send,
  ShieldCheck,
  Siren,
  Sparkles,
  Star,
  ThumbsUp,
  Timer,
  Unlock,
  UploadCloud,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { SAFETY_CATEGORIES, getCategory, sosCategoryLabel } from '../../data/catalog';
import { Avatar, Button, EmptyState, Field, InlineNotice, Modal, Segmented, Textarea } from '../../components/ui';
import { CategoryGlyph, PriorityBadge, SOSGlyph, StatusBadge } from '../../components/glyphs';
import { StatusTimeline, type TimelineStep } from '../../components/StatusTimeline';
import { UploadBox } from '../../components/UploadBox';
import { AreaMap } from '../../components/MapPicker';
import { cn, formatDate, formatTime, resizeImageFile, timeAgo } from '../../lib/utils';
import type { HelpRequest, SosAlert } from '../../types';

/* ─────────────────────────── Task list ─────────────────────────── */

type TaskTab = 'active' | 'completed';

function StartedSosCard({ alert }: { alert: SosAlert }) {
  const pushToast = useToastStore((s) => s.push);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const secs = Math.max(0, Math.floor((now - new Date(alert.createdAt).getTime()) / 1000));
  const mm = Math.floor(secs / 60);
  const ss = secs % 60;
  const hasName = Boolean(alert.citizenName);
  const who = hasName ? alert.citizenName : 'A neighbour';
  const first = hasName ? alert.citizenName.split(' ')[0] : 'your neighbour';
  const emergencyNumber = alert.officialEmergencyNumber || '112';
  const mapsHref = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${alert.lat},${alert.lng}`)}`;
  const answered = alert.recipientStatus === 'acknowledged' || alert.status === 'acknowledged';

  return (
    <section className="sos-respond-card">
      <div className="sos-respond-card__head">
        <span className="sos-respond-card__icon">
          <Siren size={22} />
        </span>
        <div>
          <p className="eyebrow eyebrow--coral">
            You’re responding · {String(mm).padStart(2, '0')}:{String(ss).padStart(2, '0')} since raised
          </p>
          <h2>
            {hasName ? `${first} needs help` : 'A neighbour needs help'} in {alert.area}
          </h2>
          <p>
            {sosCategoryLabel(alert.category)} emergency ·{' '}
            {answered ? 'You acknowledged this alert' : 'Waiting for you to acknowledge'}
          </p>
        </div>
        <span className="pill pill--coral pill--lg">
          <span className="live-dot live-dot--white" /> Live
        </span>
      </div>

      {alert.description && <blockquote className="sos-respond-card__desc">“{alert.description}”</blockquote>}

      <div className="sos-respond-card__grid">
        <div className="sos-respond-card__block">
          <span className="field__label">
            <MapPin size={15} /> Exact location · unlocked for you
          </span>
          <b>{alert.exactAddress || (answered ? 'No exact address was shared for this alert' : 'Exact address unlocks after you acknowledge')}</b>
          <span>{alert.area}, New Delhi</span>
          <div className="sos-respond-card__map">
            <AreaMap lat={alert.lat} lng={alert.lng} showLabels={false} />
          </div>
        </div>
        <div className="sos-respond-card__block">
          <span className="field__label">
            <Unlock size={15} /> Who needs help
          </span>
          <div className="sos-respond-card__person">
            <Avatar name={hasName ? alert.citizenName : 'Neighbour'} color="#B85C45" size="lg" />
            <div>
              <b>{who}</b>
              <small>
                {hasName
                  ? 'Citizen who raised the SOS — name shared because you responded'
                  : 'Their name is shared once you acknowledge the alert'}
              </small>
            </div>
          </div>
          <div className="sos-respond-card__actions">
            <a href={`tel:${emergencyNumber}`} className="btn btn--primary btn--lg">
              <span className="btn__icon">
                <Phone size={18} />
              </span>
              <span className="btn__label">Call {emergencyNumber}</span>
            </a>
            {alert.lat && alert.lng ? (
              <a href={mapsHref} target="_blank" rel="noreferrer" className="btn btn--secondary btn--lg">
                <span className="btn__icon">
                  <MapPin size={18} />
                </span>
                <span className="btn__label">Open location in Maps</span>
              </a>
            ) : null}
          </div>
          <p className="sos-respond-card__fine">
            <AlertTriangle size={14} /> HelpX does not share the citizen’s phone number and does not dispatch emergency
            services. Tell {first} to call {emergencyNumber} if they haven’t already.
          </p>
        </div>
      </div>

      <ul className="sos-respond-card__steps">
        <li>
          <CheckCircle2 size={16} /> Only head over if you can do so safely — let them know when you’ll arrive.
        </li>
        <li>
          <CheckCircle2 size={16} /> Only travel if it’s safe for you to do so.
        </li>
        <li>
          <CheckCircle2 size={16} /> {hasName ? first : 'The citizen'} or a HelpX admin closes the alert. In a real emergency, always call {emergencyNumber} first.
        </li>
      </ul>
    </section>
  );
}

export function VolunteerTasks() {
  const navigate = useNavigate();
  const requests = useAppStore((s) => s.requests);
  const offers = useAppStore((s) => s.offers);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const profileId = useAppStore((s) => s.volunteer.profile.id);
  const [tab, setTab] = useState<TaskTab>('active');

  const mine = useMemo(
    () => requests.filter((r) => r.source === 'task' && r.volunteerId === profileId),
    [requests, profileId],
  );

  const activeTasks = useMemo(
    () => mine.filter((r) => ['assigned', 'in_progress', 'awaiting_confirmation'].includes(r.status)),
    [mine],
  );

  const pendingOffers = useMemo(
    () =>
      offers.filter((o) => {
        if (!o.isSelf || o.status !== 'pending') return false;
        const r = requests.find((x) => x.id === o.requestId);
        return Boolean(r && (r.status === 'open' || r.status === 'offers'));
      }),
    [offers, requests],
  );

  // SOS alerts acknowledged by this volunteer (the alert feed drops student accounts).
  const mySos = useMemo(() => sosAlerts.filter((a) => a.recipientStatus === 'acknowledged'), [sosAlerts]);

  const completed = useMemo(
    () =>
      mine
        .filter((r) => r.status === 'completed')
        .sort((a, b) => new Date(b.completedAt ?? b.createdAt).getTime() - new Date(a.completedAt ?? a.createdAt).getTime()),
    [mine],
  );

  const activeCount = activeTasks.length + pendingOffers.length + mySos.length;

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Your tasks</p>
          <h1 className="page-title">Helping, in motion</h1>
          <p className="page-lede">
            Everything you’ve offered, everything you’re working on, and the neighbours you’ve helped so far.
          </p>
        </div>
        <Link to="/volunteer/home" className="btn btn--secondary btn--md">
          <span className="btn__label">Find more requests</span>
          <span className="btn__icon btn__icon--right">
            <ArrowRight size={16} />
          </span>
        </Link>
      </header>

      <Segmented<TaskTab>
        ariaLabel="Task filters"
        value={tab}
        onChange={setTab}
        options={[
          { value: 'active', label: 'Active', count: activeCount },
          { value: 'completed', label: 'Completed', count: completed.length },
        ]}
      />

      {tab === 'active' && (
        <>
          {mySos.map((a) => (
            <StartedSosCard key={a.id} alert={a} />
          ))}

          {activeTasks.length > 0 && (
            <section>
              <div className="section-head">
                <div>
                  <p className="eyebrow">Confirmed for you</p>
                  <h2 className="section-title">Tasks in hand</h2>
                </div>
              </div>
              <div className="task-list">
                {activeTasks.map((r) => {
                  const def = getCategory(r.category);
                  return (
                    <Link key={r.id} to={`/volunteer/tasks/${r.id}`} className={cn('vtask-card', `vtask-card--${r.status}`)}>
                      <CategoryGlyph category={r.category} size="lg" />
                      <div className="vtask-card__copy">
                        <span className="vtask-card__kicker">
                          {def.label} · {r.area} · {r.citizenShort}
                        </span>
                        <h3>{r.title}</h3>
                        <p>
                          {r.status === 'assigned'
                            ? 'You’re confirmed. Open the task to see the exact address and start.'
                            : r.status === 'in_progress'
                              ? 'In progress. Add a completion photo or note when you’re done.'
                              : `Finished — waiting for ${r.citizenShort.split(' ')[0]} to confirm and release your points.`}
                        </p>
                        <div className="vtask-card__meta">
                          <span className="pill pill--gold">+{r.pointsValue} pts</span>
                          {r.photoProofConsent ? (
                            <span className="pill pill--neutral">
                              <Camera size={12} /> Photo proof agreed
                            </span>
                          ) : (
                            <span className="pill pill--neutral">
                              <FileText size={12} /> Written note only
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="vtask-card__right">
                        <StatusBadge status={r.status} />
                        <span className="vtask-card__go">
                          {r.status === 'assigned' ? 'Start task' : r.status === 'awaiting_confirmation' ? 'View status' : 'Continue'} <ArrowRight size={15} />
                        </span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>
          )}

          {pendingOffers.length > 0 && (
            <section>
              <div className="section-head">
                <div>
                  <p className="eyebrow">Raised your hand</p>
                  <h2 className="section-title">Offers waiting on a citizen</h2>
                </div>
                <span className="section-head__aside">Nothing is shared until they confirm you</span>
              </div>
              <div className="task-list">
                {pendingOffers.map((o) => {
                  const r = requests.find((x) => x.id === o.requestId);
                  if (!r) return null;
                  const def = getCategory(r.category);
                  return (
                    <Link key={o.id} to={`/volunteer/requests/${r.id}`} className="vtask-card vtask-card--pending">
                      <CategoryGlyph category={r.category} size="lg" />
                      <div className="vtask-card__copy">
                        <span className="vtask-card__kicker">
                          {def.label} · {r.area} · {timeAgo(o.createdAt)}
                        </span>
                        <h3>{r.title}</h3>
                        <p>
                          Waiting for {r.citizenShort.split(' ')[0]} to choose. {o.message ? `Your note: “${o.message}”` : 'You didn’t add a note.'}
                        </p>
                        <div className="vtask-card__meta">
                          <span className="pill pill--violet">
                            <Clock size={12} /> Pending confirmation
                          </span>
                          <span className="pill pill--neutral">
                            <Lock size={12} /> Exact address hidden
                          </span>
                        </div>
                      </div>
                      <div className="vtask-card__right">
                        <PriorityBadge priority={r.priority} />
                        <span className="vtask-card__go">
                          View request <ArrowRight size={15} />
                        </span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>
          )}

          {activeCount === 0 && (
            <EmptyState
              icon={<HeartHandshake size={26} />}
              title="Nothing in motion right now"
              body="When you express interest or a citizen confirms you, your tasks will appear here — with their exact address unlocked only for you."
              action={
                <Button leftIcon={<ArrowRight size={16} />} onClick={() => navigate('/volunteer/home')}>
                  Browse nearby requests
                </Button>
              }
            />
          )}
        </>
      )}

      {tab === 'completed' && (
        <>
          {completed.length === 0 ? (
            <EmptyState
              icon={<Leaf size={26} />}
              title="No completed tasks yet"
              body="Finish a task and have the citizen confirm it — it will be kept here with the feedback they left."
              action={<Button onClick={() => navigate('/volunteer/home')}>Find a request</Button>}
            />
          ) : (
            <div className="task-list">
              {completed.map((r) => {
                const def = getCategory(r.category);
                return (
                  <Link key={r.id} to={`/volunteer/tasks/${r.id}`} className="vtask-card vtask-card--completed">
                    <CategoryGlyph category={r.category} size="lg" />
                    <div className="vtask-card__copy">
                      <span className="vtask-card__kicker">
                        {def.label} · {r.area} · {r.completedAt ? formatDate(r.completedAt) : formatDate(r.createdAt)}
                      </span>
                      <h3>{r.title}</h3>
                      {r.feedback ? <p>“{r.feedback}”</p> : <p>Completed and confirmed by {r.citizenShort}.</p>}
                      <div className="vtask-card__meta">
                        {typeof r.rating === 'number' && r.rating > 0 && (
                          <span className="pill pill--gold">
                            <Star size={12} fill="currentColor" /> {r.rating}.0 from {r.citizenShort.split(' ')[0]}
                          </span>
                        )}
                        <span className="pill pill--emerald">
                          <CheckCircle2 size={12} /> Completion confirmed
                        </span>
                      </div>
                    </div>
                    <div className="vtask-card__right">
                      <span className="status-badge tone-emerald">
                        <span className="status-badge__dot" /> Completed
                      </span>
                      <span className="vtask-card__go">
                        View summary <ArrowRight size={15} />
                      </span>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}

/* ─────────────────────────── Active task detail ─────────────────────────── */

export function VolunteerTaskDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const request = useAppStore((s) => s.requests.find((r) => r.id === id && r.source === 'task'));
  const maxProofs = useAppStore((s) => s.settings.maxProofPhotos);
  const startTask = useAppStore((s) => s.startTask);
  const addTaskProof = useAppStore((s) => s.addTaskProof);
  const finishTask = useAppStore((s) => s.finishTask);
  const cancelVolunteerTask = useAppStore((s) => s.cancelVolunteerTask);
  const reportConcern = useAppStore((s) => s.reportConcern);

  const [note, setNote] = useState('');
  const [sentNote, setSentNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [finishError, setFinishError] = useState<string | null>(null);

  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelBusy, setCancelBusy] = useState(false);

  const [reportOpen, setReportOpen] = useState(false);
  const [reportCategory, setReportCategory] = useState('safety_concern');
  const [reportDetail, setReportDetail] = useState('');
  const [reportSent, setReportSent] = useState(false);
  const [reportBusy, setReportBusy] = useState(false);
  const [zoomProof, setZoomProof] = useState<string | null>(null);

  if (!request) {
    return (
      <EmptyState
        icon={<HeartHandshake size={26} />}
        title="Task not found"
        body="This task may have been cancelled, or it isn’t assigned to your account."
        action={<Button onClick={() => navigate('/volunteer/tasks')}>Back to my tasks</Button>}
      />
    );
  }

  // Not a task of mine — send to the open request or the list.
  if (request.source !== 'task') {
    if (request.status === 'open' || request.status === 'offers') {
      return <Navigate to={`/volunteer/requests/${request.id}`} replace />;
    }
    return (
      <EmptyState
        icon={<Lock size={26} />}
        title="This task isn’t assigned to you"
        body="Only the volunteer a citizen confirms can open these details."
        action={<Button onClick={() => navigate('/volunteer/tasks')}>Back to my tasks</Button>}
      />
    );
  }

  const awaiting = request.status === 'awaiting_confirmation';

  const def = getCategory(request.category);
  const first = request.citizenShort.split(' ')[0];
  const fullFirst = request.citizenName.split(' ')[0];
  const isCompleted = request.status === 'completed';
  const isAssigned = request.status === 'assigned';
  const isInProgress = request.status === 'in_progress';

  const stepIndex = isAssigned ? 0 : isInProgress ? 1 : awaiting ? 2 : 3;
  const steps: TimelineStep[] = [
    { label: 'You’re confirmed', detail: `${first} chose you`, state: 'done', at: request.timeline.find((e) => e.label.includes('confirmed'))?.at },
    { label: 'Task started', detail: 'You’re on the way', state: stepIndex > 0 ? 'done' : 'current', at: request.timeline.find((e) => e.label.includes('started'))?.at },
    { label: 'Work finished', detail: request.proofs.length > 0 ? 'Completion photo added' : 'Written note left', state: stepIndex > 1 ? 'done' : stepIndex === 1 ? 'current' : 'upcoming', at: request.timeline.find((e) => e.label.includes('finished'))?.at },
    { label: `${first} confirms`, detail: 'Points are released', state: stepIndex > 2 ? 'done' : stepIndex === 2 ? 'current' : 'upcoming', at: request.completedAt },
  ];

  // A proof is usable once the backend accepts it and returns a signed URL.
  const hasUsableProof = request.proofs.some((p) => Boolean(p.url));
  const pendingProofs = request.proofs.filter((p) => !p.url).length;
  const noteOk = note.trim().length >= 5;
  const canFinish = hasUsableProof || noteOk;
  const finishHint = hasUsableProof
    ? null
    : noteOk
      ? 'HelpX normally asks for at least one completion photo before a task is finished. If photos are required for this task, add one above — otherwise you can try submitting now.'
      : 'Add at least one completion photo (clear, no faces or ID documents). If you can’t take one, write a completion note of at least 5 characters and HelpX will accept it only where photos aren’t required.';

  const handleFiles = async (files: File[]) => {
    setFinishError(null);
    const remaining = Math.max(0, maxProofs - request.proofs.length);
    if (remaining === 0) {
      setFinishError(`You can add up to ${maxProofs} proof photos.`);
      return;
    }
    let uploaded = 0;
    for (const file of files.slice(0, remaining)) {
      try {
        const dataUrl = await resizeImageFile(file, 1280);
        const blob = await (await fetch(dataUrl)).blob();
        const type = ['image/jpeg', 'image/png', 'image/webp'].includes(blob.type) ? blob.type : 'image/jpeg';
        const ext = type === 'image/png' ? '.png' : type === 'image/webp' ? '.webp' : '.jpg';
        const upload = new File([blob], `${file.name.replace(/\.[^.]+$/, '') || 'completion-photo'}${ext}`, { type });
        const res = await addTaskProof(request.id, { file: upload });
        if (!res.ok) {
          setFinishError(res.error);
          pushToast(res.error, 'error');
          break;
        }
        uploaded += 1;
      } catch {
        pushToast('That image couldn’t be read. Try a JPG, PNG or WebP photo.', 'error');
      }
    }
    if (uploaded > 0) {
      pushToast(
        `${uploaded === 1 ? 'Completion photo' : `${uploaded} completion photos`} uploaded. Make sure no faces are visible.`,
        'success',
      );
    }
  };

  const doFinish = async () => {
    setFinishError(null);
    if (!canFinish) {
      setFinishError(finishHint ?? 'Add a completion photo or a short note before finishing.');
      return;
    }
    setBusy(true);
    const res = await finishTask(request.id, note);
    setBusy(false);
    if (!res.ok) {
      setFinishError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    setSentNote(note.trim());
    setNote('');
    pushToast(`${first} has been asked to confirm. Your points are released once they do.`, 'success');
  };

  const openReport = () => {
    setReportCategory('safety_concern');
    setReportDetail('');
    setReportSent(false);
    setReportOpen(true);
  };

  const submitReport = async () => {
    setReportBusy(true);
    const res = await reportConcern({
      reporterRole: 'volunteer',
      category: reportCategory,
      description: reportDetail,
      requestId: request.id,
      requestTitle: request.title,
    });
    setReportBusy(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setReportSent(true);
    pushToast('Report received. The safety team will review it.', 'success');
  };

  const submitCancel = async () => {
    setCancelBusy(true);
    const res = await cancelVolunteerTask(request.id, cancelReason);
    setCancelBusy(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setCancelOpen(false);
    pushToast(`Task cancelled. ${first} has been told and the request is back in the feed for someone else.`, 'info');
    navigate('/volunteer/tasks');
  };

  const doStart = async () => {
    const res = await startTask(request.id);
    pushToast(res.ok ? `Started. ${first} has been told you’re on the way.` : res.error, res.ok ? 'success' : 'error');
  };

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/volunteer/tasks')}>
            <ArrowLeft size={15} /> My tasks
          </button>
          <p className="eyebrow">{isCompleted ? 'Completed task' : awaiting ? 'Awaiting citizen confirmation' : 'Active task'}</p>
          <h1 className="page-title">{request.title}</h1>
          <p className="page-lede">
            {isCompleted
              ? `${first} confirmed this task is complete. Here’s the record and what they said.`
              : awaiting
                ? `You marked the work as finished. ${first} has been asked to confirm — points are released as soon as they do.`
                : isInProgress
                  ? `You’re on the task. When you’re done, add a completion photo (no faces) and an optional short note.`
                  : `${first} confirmed you. Their full name and exact address are now unlocked for you only.`}
          </p>
        </div>
        <StatusBadge status={request.status} />
      </header>

      <div className="task-grid">
        <div className="task-grid__main">
          {!isCompleted && (
            <section className="card task-progress">
              <div className="task-progress__top">
                <div>
                  <p className="eyebrow">Live progress</p>
                  <h2 className="card__title">Where things stand</h2>
                </div>
                <span className="task-progress__updated">
                  <Clock size={14} /> Updated {timeAgo(request.timeline[request.timeline.length - 1]?.at ?? request.createdAt)}
                </span>
              </div>
              <StatusTimeline steps={steps} variant="horizontal" />
            </section>
          )}

          {/* ── Completed summary ── */}
          {isCompleted && (
            <>
              <section className="card vol-done-card">
                <div className="vol-done-card__seal">
                  <CheckCircle2 size={34} />
                </div>
                <p className="eyebrow">Task complete</p>
                <h2 className="card__title">{first} confirmed your help</h2>
                <p className="vol-done-card__lede">
                  “{request.title}” was marked complete on {request.completedAt ? `${formatDate(request.completedAt)} at ${formatTime(request.completedAt)}` : formatDate(request.createdAt)}.
                </p>
                <InlineNotice tone="info" icon={<Sparkles size={17} />} title="Points were credited on confirmation">
                  Base task points (plus a feedback bonus when {first} left a 5-star or 4-star rating) were added to your
                  balance. Your points ledger shows the exact amounts.
                </InlineNotice>
                <div className="card__actions">
                  <Link to="/volunteer/points" className="btn btn--primary btn--md">
                    <span className="btn__icon">
                      <Sparkles size={16} />
                    </span>
                    <span className="btn__label">View points &amp; certificates</span>
                  </Link>
                  <Button variant="secondary" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/volunteer/tasks')}>
                    Back to my tasks
                  </Button>
                </div>
              </section>

              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">What {first} said</p>
                    <h2 className="card__title">Rating &amp; feedback</h2>
                  </div>
                  {typeof request.rating === 'number' && request.rating > 0 && (
                    <span className="pill pill--gold pill--lg">
                      <Star size={14} fill="currentColor" /> {request.rating}.0 out of 5
                    </span>
                  )}
                </div>
                {request.feedback ? (
                  <blockquote className="vol-done-card__quote">“{request.feedback}”</blockquote>
                ) : (
                  <p className="card__sub">
                    {first} confirmed the task but hasn’t written a note. A 5-star confirmation adds a feedback bonus of up
                    to 5 points to your balance.
                  </p>
                )}
                {request.proofs.length > 0 && (
                  <>
                    <span className="field__label">
                      <Camera size={15} /> Completion photo{request.proofs.length > 1 ? 's' : ''} you added
                    </span>
                    <div className="proof-grid">
                      {request.proofs.map((p, i) => (
                        <button key={p.id} type="button" className="proof-tile" onClick={() => p.url && setZoomProof(p.url)}>
                          {p.url ? <img src={p.url} alt={`Completion proof ${i + 1}`} /> : <ImageOff size={24} />}
                          <span>{p.caption || `Photo ${i + 1}`}</span>
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </section>
            </>
          )}

          {/* ── Unlocked citizen details ── */}
          {(isAssigned || isInProgress || awaiting) && (
            <section className="card citizen-unlock">
              <div className="citizen-unlock__banner">
                <span className="citizen-unlock__banner-icon">
                  <Unlock size={20} />
                </span>
                <div>
                  <b>Exact details unlocked — for you only</b>
                  <p>
                    {first} confirmed you, so you can see their full name and exact address. Phone numbers are not shared
                    by HelpX. Please don’t share these details with anyone else.
                  </p>
                </div>
                <span className="pill pill--emerald">
                  <ShieldCheck size={13} /> Private to you
                </span>
              </div>

              <div className="citizen-unlock__grid">
                <div className="citizen-unlock__person">
                  <Avatar name={request.citizenName} color="#B85C45" size="xl" />
                  <div>
                    <h3>{request.citizenName}</h3>
                    <p className="citizen-unlock__meta">
                      <BadgeCheck size={14} /> Verified citizen · {request.area}
                    </p>
                    <div className="citizen-unlock__contact">
                      <div className="contact-tile">
                        <span className="contact-tile__icon">
                          <Phone size={18} />
                        </span>
                        <span>
                          <small>Phone number</small>
                          <b>Not shared by HelpX</b>
                        </span>
                      </div>
                      <Link to="/volunteer/notifications" className="contact-tile">
                        <span className="contact-tile__icon contact-tile__icon--soft">
                          <MessageSquareText size={18} />
                        </span>
                        <span>
                          <small>Updates</small>
                          <b>See task notifications</b>
                        </span>
                      </Link>
                    </div>
                  </div>
                </div>

                <div className="citizen-unlock__address">
                  <span className="field__label">
                    <MapPin size={15} /> Exact address
                  </span>
                  <b>{request.exactAddress}</b>
                  <span>{request.area}, New Delhi</span>
                  <div className="citizen-unlock__map">
                    <AreaMap lat={request.lat} lng={request.lng} showLabels={false} />
                  </div>
                </div>
              </div>

              <div className="task-chips">
                <span className="meta-chip">
                  <Camera size={14} /> Completion photo · no faces
                </span>
                <span className="meta-chip meta-chip--soft">
                  <Sparkles size={14} /> +{request.pointsValue} base points
                </span>
                <span className="meta-chip meta-chip--soft">
                  <Clock size={14} /> {request.scheduledFor ? `Scheduled ${formatDate(request.scheduledFor)}` : 'Flexible today'}
                </span>
              </div>
            </section>
          )}

          {/* ── Start step ── */}
          {isAssigned && (
            <section className="card start-task-card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Step 1 · Head over</p>
                  <h2 className="card__title">Ready to start?</h2>
                  <p className="card__sub">
                    Let {first} know you’re on the way. They’ll see “on the way” in their HelpX updates.
                  </p>
                </div>
              </div>
              <div className="start-task-card__actions">
                <Button
                  size="lg"
                  leftIcon={<PlayCircle size={19} />}
                  onClick={() => void doStart()}
                >
                  Start task · I’m on the way
                </Button>
                <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => setCancelOpen(true)}>
                  Cancel task
                </Button>
              </div>
            </section>
          )}

          {/* ── Proof / note step ── */}
          {isInProgress && (
            <section className="card proof-form-card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Step 2 · Finish up</p>
                  <h2 className="card__title">{request.photoProofConsent ? 'Add a completion photo' : 'Leave a completion note'}</h2>
                  <p className="card__sub">
                    Photograph only the finished task, items or area — never a person’s face, and never pressure anyone
                    to be in the photo. A short note is optional but helps {first} confirm with confidence.
                  </p>
                </div>
                <span className="pill pill--emerald">
                  <Camera size={13} /> No faces · no ID documents
                </span>
              </div>

              <div className="upload-block">
                <span className="field__label">
                  <Camera size={15} /> Completion photo · {request.proofs.length} of {maxProofs} added
                </span>
                <UploadBox
                  title="Add a photo of the finished task"
                  hint={`JPG, PNG or WebP · up to ${maxProofs} photo${maxProofs === 1 ? '' : 's'} · no faces, no ID documents`}
                  icon={<UploadCloud size={21} />}
                  accept="image/jpeg,image/png,image/webp"
                  multiple
                  maxFiles={Math.max(1, maxProofs - request.proofs.length)}
                  previews={request.proofs.map((p, i) => ({
                    id: p.id,
                    name: p.caption || `Completion photo ${i + 1}`,
                    url: p.url ?? undefined,
                  }))}
                  onFiles={(files) => void handleFiles(files)}
                />
                {request.proofs.length < maxProofs && (
                  <div className="proof-demo-row">
                    <span>
                      Photos are uploaded securely as soon as you choose them. {pendingProofs > 0
                        ? `${pendingProofs} photo${pendingProofs > 1 ? 's are' : ' is'} still being checked — it becomes usable once accepted.`
                        : `You can add ${maxProofs - request.proofs.length} more.`}
                    </span>
                  </div>
                )}
                <div className="proof-guidance">
                  <span>
                    <Check size={14} /> Photograph the finished task, tidy area or delivered items
                  </span>
                  <span>
                    <X size={14} /> Do not include faces, children or ID documents
                  </span>
                  <span>
                    <X size={14} /> Don’t photograph inside rooms beyond what was needed
                  </span>
                </div>
              </div>

              <Field
                label="Anything to add? (optional note)"
                hint="Up to 500 characters. Shown to the citizen with your photos and saved in the task record."
              >
                <Textarea
                  rows={4}
                  maxLength={500}
                  value={note}
                  onChange={(e) => {
                    setNote(e.target.value);
                    setFinishError(null);
                  }}
                  placeholder="e.g. Bags were left just inside the door as asked, and the lift is still out."
                />
              </Field>

              {finishError && (
                <InlineNotice tone="danger" icon={<AlertTriangle size={17} />}>
                  {finishError}
                </InlineNotice>
              )}

              <div className="proof-form-card__foot">
                <Button
                  size="lg"
                  loading={busy}
                  disabled={!canFinish || busy}
                  leftIcon={!busy ? <Send size={17} /> : undefined}
                  onClick={() => void doFinish()}
                >
                  {busy ? 'Sending…' : `Mark as finished & send to ${first}`}
                </Button>
                <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => setCancelOpen(true)}>
                  Cancel task
                </Button>
              </div>
              {finishHint ? (
                <p className="proof-form-card__hint">
                  <Info size={14} /> {finishHint}
                </p>
              ) : (
                <p className="proof-form-card__hint">
                  <ShieldCheck size={14} /> Once you mark it finished, {first} is asked to confirm. Points are only
                  released after they confirm.
                </p>
              )}
            </section>
          )}

          {/* ── Awaiting confirmation ── */}
          {awaiting && (
            <section className="card waiting-confirm-card">
              <div className="waiting-confirm-card__top">
                <span className="waiting-confirm-card__pulse">
                  <Timer size={26} />
                </span>
                <div>
                  <p className="eyebrow">Waiting on {first}</p>
                  <h2 className="card__title">Your part is done. They’ve been asked to confirm.</h2>
                  <p className="card__sub">
                    Points are released to your balance the moment {first} confirms. If something wasn’t right, they can
                    flag it with the safety team.
                  </p>
                </div>
              </div>

              <div className="proof-block">
                {request.proofs.length > 0 ? (
                  <>
                    <div className="proof-block__head">
                      <span className="field__label">
                        <Camera size={15} /> Completion photo{request.proofs.length > 1 ? 's' : ''} · visible only to you, {first} and HelpX reviewers
                      </span>
                      <span className="pill pill--emerald">
                        <ShieldCheck size={13} /> Faces never required
                      </span>
                    </div>
                    <div className="proof-grid">
                      {request.proofs.map((p, i) => (
                        <button key={p.id} type="button" className="proof-tile" onClick={() => p.url && setZoomProof(p.url)}>
                          {p.url ? <img src={p.url} alt={`Completion proof ${i + 1}`} /> : <ImageOff size={24} />}
                          <span>{p.caption || `Photo ${i + 1}`}</span>
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="note-proof">
                    <span className="note-proof__icon">
                      <FileText size={22} />
                    </span>
                    <div>
                      <span className="field__label">Completion note</span>
                      <p className="note-proof__text">
                        {sentNote ? `“${sentNote}”` : 'No completion photo or note was attached.'}
                      </p>
                      <small>Notes written before you reload this page aren’t shown again here.</small>
                    </div>
                  </div>
                )}
              </div>
            </section>
          )}

          {/* ── Activity ── */}
          <section className="card">
            <div className="card__head">
              <div>
                <p className="eyebrow">Activity</p>
                <h2 className="card__title">Task record</h2>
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
                        {formatDate(e.at)} · {formatTime(e.at)} ·{' '}
                        {e.actor === 'citizen'
                          ? first
                          : e.actor === 'volunteer'
                            ? 'You'
                            : e.actor === 'admin'
                              ? 'HelpX team'
                              : 'HelpX'}
                      </small>
                    </div>
                  </li>
                ))}
            </ol>
          </section>
        </div>

        <aside className="task-grid__side">
          <section className="card side-card">
            <h3 className="card__title">The request</h3>
            <div className="task-req-strip">
              <CategoryGlyph category={request.category} size="md" />
              <div>
                <b>{def.label}</b>
                <small>
                  {first} · {request.area}
                </small>
              </div>
              <PriorityBadge priority={request.priority} />
            </div>
            <p className="task-desc">{request.description}</p>
            <div className="task-chips">
              <span className="skill-chip">
                <Camera size={12} /> Completion photo · no faces
              </span>
              <span className="skill-chip">
                <FileText size={12} /> Optional note
              </span>
            </div>
          </section>

          {(isAssigned || isInProgress || awaiting) && (
            <section className="card side-card">
              <h3 className="card__title">Keep yourself right too</h3>
              <ul className="check-list check-list--compact">
                <li>
                  <CheckCircle2 size={16} /> Only travel if it’s safe and convenient for you.
                </li>
                <li>
                  <CheckCircle2 size={16} /> No cash payments — ever. Report anyone who asks.
                </li>
                <li>
                  <CheckCircle2 size={16} /> Completion photos must never include faces or ID documents.
                </li>
                <li>
                  <CheckCircle2 size={16} /> In an emergency, call 112 first, then tell HelpX.
                </li>
              </ul>
              <div className="side-card__actions">
                <Button variant="secondary" block leftIcon={<Flag size={16} />} onClick={openReport}>
                  Report a concern
                </Button>
                {(isAssigned || isInProgress) && (
                  <Button variant="ghost" block leftIcon={<X size={16} />} onClick={() => setCancelOpen(true)}>
                    Cancel this task
                  </Button>
                )}
              </div>
            </section>
          )}

          {isCompleted && (
            <section className="card side-card">
              <h3 className="card__title">Something felt wrong?</h3>
              <p className="card__sub">
                If anything about this task made you uncomfortable, tell the safety team. You can also flag a citizen who
                behaved inappropriately.
              </p>
              <Button variant="secondary" block leftIcon={<Flag size={16} />} onClick={openReport}>
                Report a concern
              </Button>
            </section>
          )}

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <HeartHandshake size={17} />
            </span>
            <div>
              <b>Heart of the matter</b>
              <p>
                You offered time and {first} trusted you with their address. Leaving things tidy and respecting their
                privacy is what makes HelpX feel safe for everyone.
              </p>
            </div>
          </section>

          {isCompleted && (
            <Link to="/volunteer/points" className="card side-card side-card--link">
              <span className="side-card__tip-icon">
                <ThumbsUp size={17} />
              </span>
              <div>
                <b>See your points grow</b>
                <p>Every confirmed task adds to your balance — redeem it for signed certificates.</p>
              </div>
              <ArrowRight size={17} />
            </Link>
          )}
        </aside>
      </div>

      {/* Proof zoom */}
      <Modal open={Boolean(zoomProof)} onClose={() => setZoomProof(null)} title="Completion photo" eyebrow="Shared with the citizen for confirmation" size="lg">
        {zoomProof && (
          <div className="proof-zoom">
            <img src={zoomProof} alt="Completion proof enlarged" />
            <p>
              <ShieldCheck size={14} /> No faces should appear in completion photos. If one slipped in, tell the HelpX
              safety team straight away so an admin can handle it.
            </p>
          </div>
        )}
      </Modal>

      {/* Cancel task */}
      <Modal
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancel this task?"
        eyebrow={`Let ${fullFirst} know`}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCancelOpen(false)}>
              Keep the task
            </Button>
            <Button
              variant="danger"
              loading={cancelBusy}
              disabled={cancelReason.trim().length < 5 || cancelBusy}
              onClick={() => void submitCancel()}
            >
              Cancel task
            </Button>
          </>
        }
      >
        <Field label="Why can’t you make it?" hint="At least 5 characters. Shared with the citizen so they can find someone else quickly.">
          <Textarea
            rows={3}
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
            placeholder="e.g. A family emergency came up and I can’t make it in time."
          />
        </Field>
        <p className="modal-fine">
          <Info size={13} /> Cancelling after a citizen confirmed you is recorded in the task history and visible to the
          safety team. You lose access to their exact address straight away.
        </p>
      </Modal>

      {/* Report concern */}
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
                loading={reportBusy}
                disabled={reportDetail.trim().length < 10 || reportBusy}
                onClick={() => void submitReport()}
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
              This report is now in the admin safety queue with the task details and a timestamp. If you’re in immediate
              danger, call 112.
            </p>
          </div>
        ) : (
          <div className="report-form">
            <p className="report-form__lead">
              Reporting about “{request.title}”. The admin team sees this report and the task record; the report is
              handled confidentially.
            </p>
            <Field label="What’s this about?">
              <select className="input select" value={reportCategory} onChange={(e) => setReportCategory(e.target.value)}>
                {SAFETY_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Tell us what happened" hint="At least 10 characters. Include what you expected instead.">
              <Textarea
                rows={4}
                value={reportDetail}
                onChange={(e) => setReportDetail(e.target.value)}
                placeholder="Describe the concern in your own words…"
              />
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

// Keep helper types referenced for downstream tooling.
export type { HelpRequest };
