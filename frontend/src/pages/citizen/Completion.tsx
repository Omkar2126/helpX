import { useMemo, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Camera,
  CheckCircle2,
  FileText,
  Flag,
  HeartHandshake,
  ImageOff,
  Info,
  Lock,
  MapPin,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  ThumbsUp,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { getCategory, SAMPLE_FEEDBACK } from '../../data/catalog';
import { Avatar, Button, EmptyState, Field, InlineNotice, Modal, Stars, Textarea } from '../../components/ui';
import { CategoryGlyph } from '../../components/glyphs';
import { StatusTimeline, type TimelineStep } from '../../components/StatusTimeline';
import { cn, formatDate, formatTime } from '../../lib/utils';

export function CitizenCompletion() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const request = useAppStore((s) => s.requests.find((r) => r.id === id));
  const confirmCompletion = useAppStore((s) => s.confirmCompletionByCitizen);
  const submitFeedback = useAppStore((s) => s.submitCitizenFeedback);
  const bonusFive = useAppStore((s) => s.settings.bonusFiveStars);
  const bonusFour = useAppStore((s) => s.settings.bonusFourStars);

  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [safetyFlag, setSafetyFlag] = useState(false);
  const [safetyDetail, setSafetyDetail] = useState('');
  const [flagOpen, setFlagOpen] = useState(false);
  const [flagText, setFlagText] = useState('');
  const [justSubmitted, setJustSubmitted] = useState(false);
  const [zoomProof, setZoomProof] = useState<string | null>(null);

  const proof = request?.proofs?.[0];
  const alreadyRated = Boolean(request && request.status === 'completed' && typeof request.rating === 'number' && request.rating > 0);
  const feedbackDone = alreadyRated && ((request?.feedback?.length ?? 0) > 0 || Boolean(request?.safetyFlag));
  const hasFeedback = useMemo(() => Boolean(request && request.rating), [request]);

  if (!request) {
    return (
      <EmptyState
        icon={<HeartHandshake size={26} />}
        title="Request not found"
        body="We couldn’t find this task to review."
        action={<Button onClick={() => navigate('/citizen/home')}>Back home</Button>}
      />
    );
  }
  if (request.status === 'cancelled') return <Navigate to={`/citizen/requests/${request.id}/task`} replace />;
  if (['open', 'offers'].includes(request.status)) return <Navigate to={`/citizen/requests/${request.id}/offers`} replace />;
  if (request.status === 'assigned' || request.status === 'in_progress') return <Navigate to={`/citizen/requests/${request.id}/task`} replace />;

  const def = getCategory(request.category);
  const volunteer = request.volunteer;
  const vFirst = volunteer?.name.split(' ')[0] ?? 'your volunteer';
  const isAwaiting = request.status === 'awaiting_confirmation';

  const steps: TimelineStep[] = [
    { label: 'Posted', state: 'done', at: request.createdAt },
    { label: 'Volunteer confirmed', state: 'done', at: request.timeline.find((e) => e.label.includes('confirmed'))?.at },
    { label: 'Work finished', state: 'done', at: request.timeline.find((e) => e.label.includes('finished'))?.at },
    { label: 'You confirm', state: isAwaiting ? 'current' : 'done', at: request.completedAt },
    { label: 'Feedback', state: hasFeedback ? 'done' : isAwaiting ? 'upcoming' : 'current' },
  ];

  const handleConfirm = () => {
    confirmCompletion(request.id);
    pushToast('Completion confirmed. One last step — how did it go?', 'success');
  };

  const handleFeedback = () => {
    if (rating === 0) return;
    if (safetyFlag && safetyDetail.trim().length < 10) return;
    submitFeedback(request.id, rating, comment, safetyFlag, safetyDetail);
    setJustSubmitted(true);
    pushToast(
      safetyFlag
        ? 'Safety concern received. Our team will review it — no bonus points were awarded.'
        : 'Thank you — your feedback has been shared.',
      safetyFlag ? 'info' : 'success',
    );
  };

  const bonusPreview = safetyFlag ? 0 : rating >= 5 ? bonusFive : rating >= 4 ? bonusFour : 0;

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/home')}>
            <ArrowLeft size={15} /> Home
          </button>
          <p className="eyebrow">{request.status === 'completed' ? 'Completed task' : 'Almost there'}</p>
          <h1 className="page-title">
            {isAwaiting ? `Did ${vFirst} finish the task?` : feedbackDone || justSubmitted ? 'Thank you for the feedback' : 'How did it go?'}
          </h1>
          <p className="page-lede">
            {isAwaiting
              ? 'Check the work and confirm. Points are only released to your volunteer after you confirm.'
              : 'Your rating helps good volunteers stand out, and it keeps the community safe.'}
          </p>
        </div>
        {request.status === 'completed' && (
          <span className="pill pill--emerald pill--lg">
            <CheckCircle2 size={15} /> Completed {request.completedAt ? formatDate(request.completedAt) : ''}
          </span>
        )}
      </header>

      <section className="card completion-timeline">
        <StatusTimeline steps={steps} />
      </section>

      <div className="completion-grid">
        <div className="completion-main">
          {/* Step 1 — confirm completion */}
          {isAwaiting && (
            <section className="card confirm-card">
              <div className="confirm-card__head">
                <span className="confirm-card__icon">
                  <CheckCircle2 size={24} />
                </span>
                <div>
                  <p className="eyebrow">Your confirmation</p>
                  <h2 className="card__title">{vFirst} marked the work as finished</h2>
                  <p className="card__sub">
                    {request.photoProofConsent
                      ? 'Review the completion photo below. By confirming, you agree the help was completed as described.'
                      : 'You opted out of photo proof, so no photos were taken. Read the note below and confirm if the help was completed.'}
                  </p>
                </div>
              </div>

              <div className="proof-block">
                {request.photoProofConsent ? (
                  request.proofs.length > 0 ? (
                    <>
                      <div className="proof-block__head">
                        <span className="field__label">
                          <Camera size={15} /> Completion photo · added by {vFirst}
                        </span>
                        <span className="pill pill--emerald">
                          <ShieldCheck size={13} /> Consent given · no faces
                        </span>
                      </div>
                      <div className="proof-grid">
                        {request.proofs.map((p) => (
                          <button key={p.id} type="button" className="proof-tile" onClick={() => p.url && setZoomProof(p.url)}>
                            {p.url ? <img src={p.url} alt={`Completion proof: ${p.fileName}`} /> : <ImageOff size={24} />}
                            <span>{p.fileName}</span>
                          </button>
                        ))}
                      </div>
                      <p className="proof-block__note">
                        <Lock size={13} /> Only you and {vFirst} can see this photo. Faces are never required or
                        requested. If a photo shows a person’s face or makes you uncomfortable, choose “Something’s not
                        right” below.
                      </p>
                    </>
                  ) : (
                    <InlineNotice tone="warning" icon={<Camera size={17} />}>
                      You consented to photo proof, but no photo has been attached yet.
                    </InlineNotice>
                  )
                ) : (
                  <div className="note-proof">
                    <span className="note-proof__icon">
                      <FileText size={22} />
                    </span>
                    <div>
                      <span className="field__label">You chose not to have photos taken</span>
                      <p className="note-proof__text">“{request.completionNote || 'Finished. The task was completed as asked.'}”</p>
                      <small>Written completion note from {vFirst} · no photos requested or permitted</small>
                    </div>
                  </div>
                )}
              </div>

              <div className="confirm-actions">
                <Button size="lg" leftIcon={<CheckCircle2 size={18} />} onClick={handleConfirm}>
                  Yes, the help is complete
                </Button>
                <Button
                  size="lg"
                  variant="secondary"
                  leftIcon={<Flag size={17} />}
                  onClick={() => {
                    setFlagOpen(true);
                    setFlagText('');
                  }}
                >
                  Something’s not right
                </Button>
              </div>
              <p className="confirm-fine">
                <Info size={13} /> Confirming releases {request.pointsValue} base points to {vFirst}. If something’s
                not right, you can flag it before confirming.
              </p>
            </section>
          )}

          {/* Step 2 — feedback */}
          {request.status === 'completed' && (feedbackDone || justSubmitted) && !isAwaiting && (
            <section className="card feedback-done">
              <div className="feedback-done__seal">
                {request.safetyFlag ? <ShieldAlert size={30} /> : <HeartHandshake size={30} />}
              </div>
              <p className="eyebrow">{request.safetyFlag ? 'Safety concern received' : 'Feedback saved'}</p>
              <h2 className="card__title">
                {request.safetyFlag ? 'Thank you for telling us. We’re on it.' : `Thank you for the kind words.`}
              </h2>
              <p className="feedback-done__lede">
                {request.safetyFlag
                  ? 'Our safety team will review your report and the task record. No bonus points were awarded to the volunteer for this task. If you are in immediate danger, call 112.'
                  : `${vFirst} has received your ${request.rating}-star rating${request.bonusAwarded ? ` and a ${request.bonusAwarded}-point bonus` : ''}. Your feedback also helps us keep matching kind, capable volunteers.`}
              </p>
              {!request.safetyFlag && (
                <div className="feedback-done__rating">
                  <Stars value={request.rating ?? 0} size={22} />
                  <b>{request.rating}.0</b>
                  {request.bonusAwarded ? (
                    <span className="pill pill--gold">
                      <Sparkles size={13} /> +{request.bonusAwarded} bonus points to {vFirst}
                    </span>
                  ) : null}
                </div>
              )}
              {request.feedback && <blockquote className="feedback-done__quote">“{request.feedback}”</blockquote>}
              <div className="card__actions">
                <Button onClick={() => navigate('/citizen/home')} rightIcon={<ArrowRight size={16} />}>
                  Back to home
                </Button>
                <Button variant="secondary" onClick={() => navigate('/citizen/requests/new')}>
                  Ask for help again
                </Button>
              </div>
              {request.safetyFlag && (
                <InlineNotice tone="warning" icon={<ShieldAlert size={17} />} title="What happens next">
                  An admin reviews every safety flag with the task timeline. You can also check the status of your
                  report from Notifications. In an emergency, always call 112.
                </InlineNotice>
              )}
            </section>
          )}

          {request.status === 'completed' && !feedbackDone && !justSubmitted && !isAwaiting && (
            <section className="card feedback-card">
              <div className="feedback-card__head">
                <div>
                  <p className="eyebrow">Step 2 of 2</p>
                  <h2 className="card__title">Rate your experience with {vFirst}</h2>
                  <p className="card__sub">This is only shared with HelpX and your volunteer. It never includes your address.</p>
                </div>
                <span className="pill pill--emerald">
                  <CheckCircle2 size={14} /> Completion confirmed
                </span>
              </div>

              <div className="rating-block">
                <span className="field__label">How did it go?</span>
                <Stars
                  value={rating}
                  onChange={(v) => setRating(v)}
                  size={38}
                  label="Rate your volunteer"
                />
                <p className="rating-block__hint">
                  {rating === 0
                    ? 'Tap a star to rate'
                    : rating === 5
                      ? 'Outstanding — a real help'
                      : rating === 4
                        ? 'Good — happy with the help'
                        : rating === 3
                          ? 'Okay — it got done'
                          : rating === 2
                            ? 'Not great — something was missing'
                            : 'Poor — I’d like the team to look at this'}
                </p>
                {rating > 0 && !safetyFlag && bonusPreview > 0 && (
                  <span className="rating-block__bonus">
                    <Sparkles size={14} /> {vFirst} will receive a {bonusPreview}-point bonus for this rating
                  </span>
                )}
                {rating > 0 && rating <= 3 && !safetyFlag && (
                  <InlineNotice tone="neutral" icon={<Info size={16} />}>
                    No bonus is awarded for ratings of 1–3 stars. If something went wrong, consider flagging it below.
                  </InlineNotice>
                )}
              </div>

              <div className="feedback-quick">
                <span className="field__label">Quick notes (optional)</span>
                <div className="starter-chips">
                  {[
                    'On time and kind',
                    'Very patient and clear',
                    'Went above and beyond',
                    'Quick and helpful — thank you!',
                    'Communication could be better',
                  ].map((q) => (
                    <button
                      key={q}
                      type="button"
                      className="starter-chip"
                      onClick={() => setComment((c) => (c.trim() ? `${c.trim()} ${q}` : q))}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>

              <Field label="Add a note for your volunteer" optional hint="Kind, specific notes mean the most. Avoid sharing personal details.">
                <Textarea
                  rows={4}
                  value={comment}
                  maxLength={320}
                  placeholder={rating >= 4 ? `e.g. ${SAMPLE_FEEDBACK.five}` : 'Tell us what could have gone better…'}
                  onChange={(e) => setComment(e.target.value)}
                />
              </Field>

              <div className={cn('safety-flag', safetyFlag && 'is-on')}>
                <label className="safety-flag__toggle">
                  <input
                    type="checkbox"
                    checked={safetyFlag}
                    onChange={(e) => {
                      setSafetyFlag(e.target.checked);
                      if (!e.target.checked) setSafetyDetail('');
                    }}
                  />
                  <span>
                    <b>
                      <Flag size={16} /> I want to flag a safety or conduct concern
                    </b>
                    <small>
                      Goes straight to the HelpX safety team, skips the volunteer’s bonus, and is reviewed by a person.
                      For immediate danger, call <b>112</b>.
                    </small>
                  </span>
                </label>
                {safetyFlag && (
                  <div className="safety-flag__detail">
                    <Field label="What happened?" hint="At least 10 characters. Be specific about what made you uncomfortable or unsafe.">
                      <Textarea
                        rows={3}
                        value={safetyDetail}
                        onChange={(e) => setSafetyDetail(e.target.value)}
                        placeholder="e.g. The volunteer asked for extra cash after finishing and became insistent when I said no."
                      />
                    </Field>
                  </div>
                )}
              </div>

              <div className="feedback-submit">
                <Button
                  size="lg"
                  variant={safetyFlag ? 'danger' : 'primary'}
                  disabled={rating === 0 || (safetyFlag && safetyDetail.trim().length < 10)}
                  leftIcon={safetyFlag ? <ShieldAlert size={18} /> : <ThumbsUp size={18} />}
                  onClick={handleFeedback}
                >
                  {safetyFlag ? 'Submit feedback & flag concern' : 'Submit feedback'}
                </Button>
                <span className="feedback-submit__note">
                  {rating === 0
                    ? 'Choose a star rating to continue.'
                    : safetyFlag && safetyDetail.trim().length < 10
                      ? 'Tell us a little more about the concern.'
                      : 'You can only submit feedback once.'}
                </span>
              </div>
            </section>
          )}

          {/* Summary always shown for completed */}
          {request.status === 'completed' && (
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Task summary</p>
                  <h2 className="card__title">{request.title}</h2>
                </div>
                <span className="status-badge tone-emerald">
                  <span className="status-badge__dot" /> Completed
                </span>
              </div>
              <div className="task-req-strip">
                <CategoryGlyph category={request.category} size="lg" />
                <div>
                  <b>{def.label}</b>
                  <small>
                    {request.area}, New Delhi · requested {formatDate(request.createdAt)} · completed{' '}
                    {request.completedAt ? `${formatDate(request.completedAt)} at ${formatTime(request.completedAt)}` : ''}
                  </small>
                </div>
              </div>
              <p className="task-desc">{request.description}</p>
              {volunteer && (
                <div className="summary-vol">
                  <Avatar name={volunteer.name} initials={volunteer.initials} color={volunteer.color} size="md" />
                  <div>
                    <b>{volunteer.name}</b>
                    <small>
                      <BadgeCheck size={13} /> {volunteer.code} · {volunteer.rating}★ · {volunteer.tasksCompleted} tasks before this one
                    </small>
                  </div>
                  {typeof request.rating === 'number' && (
                    <span className="summary-vol__rating">
                      <Star size={14} fill="currentColor" /> {request.rating}.0
                    </span>
                  )}
                </div>
              )}
            </section>
          )}
        </div>

        <aside className="completion-side">
          {volunteer && (
            <section className="card side-card">
              <h3 className="card__title">Your volunteer</h3>
              <div className="completion-vol">
                <Avatar name={volunteer.name} initials={volunteer.initials} color={volunteer.color} size="lg" />
                <div>
                  <b>{volunteer.name}</b>
                  <small>
                    <BadgeCheck size={13} /> Verified · {volunteer.code}
                  </small>
                  <span className="completion-vol__stats">
                    <Star size={13} fill="currentColor" /> {volunteer.rating} · {volunteer.tasksCompleted} tasks
                  </span>
                </div>
              </div>
              {volunteer.bio && <p className="completion-vol__bio">{volunteer.bio}</p>}
              {(volunteer.distanceKm != null || (volunteer.languages?.length ?? 0) > 0) && (
                <p className="side-card__fine">
                  <MapPin size={13} />
                  {volunteer.distanceKm != null ? ` ${volunteer.distanceKm} km away` : ''}
                  {volunteer.languages && volunteer.languages.length > 0 ? ` · ${volunteer.languages.join(', ')}` : ''}
                </p>
              )}
            </section>
          )}

          <section className="card side-card">
            <h3 className="card__title">Points for this task</h3>
            <ul className="points-breakdown">
              <li>
                <span>Base points · {def.short}</span>
                <b>+{request.pointsValue}</b>
              </li>
              <li>
                <span>
                  Feedback bonus{' '}
                  <small>{request.rating ? (request.safetyFlag ? 'skipped · safety flag' : request.rating >= 5 ? '5-star rating' : request.rating >= 4 ? '4-star rating' : 'no bonus under 4 stars') : `5★ = +${bonusFive} · 4★ = +${bonusFour}`}</small>
                </span>
                <b>
                  {typeof request.bonusAwarded === 'number'
                    ? `${request.bonusAwarded > 0 ? '+' : ''}${request.bonusAwarded}`
                    : bonusPreview > 0
                      ? `+${bonusPreview}`
                      : '—'}
                </b>
              </li>
              <li className="points-breakdown__total">
                <span>To {vFirst}</span>
                <b>
                  {request.status === 'completed' ? (request.basePointsAwarded ?? request.pointsValue) + (request.bonusAwarded ?? 0) : request.pointsValue + bonusPreview} pts
                </b>
              </li>
            </ul>
            <p className="side-card__fine">
              <Lock size={13} /> Points are only released after you confirm completion. A safety flag always skips
              the bonus.
            </p>
          </section>

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <ShieldCheck size={17} />
            </span>
            <div>
              <b>Your privacy after completion</b>
              <p>
                {vFirst} keeps access to this task record for safety and support, but can no longer see your phone
                number in the app. Ask us to remove the record at any time.
              </p>
            </div>
          </section>

          <Link to="/citizen/home" className="text-link">
            Back to home <ArrowRight size={14} />
          </Link>
        </aside>
      </div>

      {/* Proof zoom */}
      <Modal open={Boolean(zoomProof)} onClose={() => setZoomProof(null)} title="Completion photo" eyebrow="Shared with you for review" size="lg">
        {zoomProof && (
          <div className="proof-zoom">
            <img src={zoomProof} alt="Completion proof enlarged" />
            <p>
              <ShieldCheck size={14} /> Faces are never required. If this photo includes someone’s face or feels
              inappropriate, close this and choose “Something’s not right”.
            </p>
          </div>
        )}
      </Modal>

      {/* Something's not right */}
      <Modal
        open={flagOpen}
        onClose={() => setFlagOpen(false)}
        title="Something’s not right?"
        eyebrow="Before you confirm"
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setFlagOpen(false)}>
              Go back
            </Button>
            <Button
              variant="danger"
              disabled={flagText.trim().length < 10}
              onClick={() => {
                // Confirm completion so the record can be rated/reviewed, then flag via feedback form below.
                confirmCompletion(request.id);
                setComment(flagText.trim());
                setSafetyFlag(true);
                setSafetyDetail(flagText.trim());
                setFlagOpen(false);
                pushToast('Completion recorded. Add a safety flag below so the team reviews it.', 'info');
              }}
            >
              Continue to flag this task
            </Button>
          </>
        }
      >
        <div className="report-form">
          <p className="report-form__lead">
            If the task wasn’t completed as described, or something felt unsafe, tell us here. You’ll still confirm the
            record so our team can review it, and you can add a safety flag on the next step — which skips {vFirst}’s
            bonus.
          </p>
          <Field label="What’s not right?" hint="At least 10 characters.">
            <Textarea rows={4} value={flagText} onChange={(e) => setFlagText(e.target.value)} placeholder="e.g. The work was only half done, or the photo shows something I didn’t agree to." />
          </Field>
          <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
            If you are in immediate danger or this is a medical emergency, close this and call 112.
          </InlineNotice>
        </div>
      </Modal>
    </div>
  );
}
