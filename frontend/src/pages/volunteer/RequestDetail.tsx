import { useMemo, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  CalendarClock,
  Camera,
  Check,
  CheckCircle2,
  Clock,
  Eye,
  HeartHandshake,
  Info,
  Lock,
  MapPin,
  MessageCircle,
  Send,
  ShieldCheck,
  Sparkles,
  Star,
  Timer,
  Unlock,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { getCategory } from '../../data/catalog';
import { Field, InlineNotice, Button, EmptyState, Modal, Textarea } from '../../components/ui';
import { CategoryGlyph, PriorityBadge } from '../../components/glyphs';
import { AreaMap } from '../../components/MapPicker';
import { cn, formatDate, formatTime, timeAgo } from '../../lib/utils';

export function VolunteerRequestDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const request = useAppStore((s) => s.requests.find((r) => r.id === id));
  const allOffers = useAppStore((s) => s.offers);
  const offers = useMemo(() => allOffers.filter((o) => o.requestId === id), [allOffers, id]);
  const profile = useAppStore((s) => s.volunteer.profile);
  const verification = useAppStore((s) => s.volunteer.verification);
  const expressInterest = useAppStore((s) => s.expressInterest);
  const withdrawOffer = useAppStore((s) => s.withdrawOffer);

  const myOffer = useMemo(
    () =>
      offers
        .filter((o) => o.isSelf || o.volunteerId === profile.id)
        .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())[0],
    [offers, profile.id],
  );
  const otherOffers = offers.filter((o) => !o.isSelf && o.volunteerId !== profile.id && o.status === 'pending').length;

  const [note, setNote] = useState('');
  const [sending, setSending] = useState(false);
  const [withdrawOpen, setWithdrawOpen] = useState(false);

  const waiting = myOffer?.status === 'pending';

  if (!request) {
    return (
      <EmptyState
        icon={<HeartHandshake size={26} />}
        title="Request not found"
        body="This request may have been closed or removed from the neighbourhood feed."
        action={
          <Button leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/volunteer/home')}>
            Back to nearby requests
          </Button>
        }
      />
    );
  }

  // Already assigned to me — go straight to the task room.
  if (
    (request.taskId || request.volunteerId === profile.id) &&
    ['assigned', 'in_progress', 'awaiting_confirmation', 'completed'].includes(request.status)
  ) {
    return <Navigate to={`/volunteer/tasks/${request.id}`} replace />;
  }

  const def = getCategory(request.category);
  const skills = request.ai?.skills?.length ? request.ai.skills : def.skills;
  const mySkillOverlap = profile.skills.filter((s) => skills.includes(s));
  const firstName = request.citizenShort.split(' ')[0];
  const isOpen = request.status === 'open' || request.status === 'offers';
  const isStudent = profile.accountType === 'student';
  const displayArea = request.area;

  const submitInterest = async () => {
    if (verification.status !== 'approved') {
      pushToast('Your verification needs to be approved before you can express interest.', 'error');
      return;
    }
    setSending(true);
    const res = await expressInterest(request.id, note);
    setSending(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setNote('');
    pushToast(`${firstName} has been told you can help. They choose who to confirm.`, 'success');
  };

  /* ── Waiting state: I've raised my hand ───────────────────────── */
  if (isOpen && waiting && myOffer) {
    return (
      <div className="page-stack">
        <header className="page-head">
          <div>
            <button type="button" className="back-link" onClick={() => navigate('/volunteer/home')}>
              <ArrowLeft size={15} /> Nearby requests
            </button>
            <p className="eyebrow">Interest sent</p>
            <h1 className="page-title">Waiting for {firstName} to choose</h1>
            <p className="page-lede">
              Your offer is with {firstName}. They compare everyone who raised a hand and confirm the person they feel
              comfortable with — it isn’t first-come-first-served.
            </p>
          </div>
          <span className="pill pill--violet pill--lg">
            <Clock size={15} /> Pending confirmation
          </span>
        </header>

        <div className="request-detail-grid">
          <div className="request-detail-main">
            <section className="card waiting-card">
              <div className="waiting-card__seal">
                <span className="waiting-card__pulse" aria-hidden />
                <Send size={28} />
              </div>
              <h2 className="card__title">Your note is on its way to {firstName}</h2>
              <p className="card__sub">
                We’ll update this page the moment {firstName} confirms you — it refreshes automatically every few
                seconds.
              </p>
              {myOffer.message ? (
                <blockquote className="waiting-card__note">
                  <MessageCircle size={15} /> “{myOffer.message}”
                </blockquote>
              ) : (
                <p className="waiting-card__none">You didn’t add a note. A short hello can help a citizen feel at ease.</p>
              )}
              <div className="waiting-card__flow">
                <div className="queue-step is-done">
                  <span>
                    <Check size={14} />
                  </span>
                  <div>
                    <b>You raised your hand</b>
                    <small>{timeAgo(myOffer.createdAt)}</small>
                  </div>
                </div>
                <div className="queue-step is-current">
                  <span>2</span>
                  <div>
                    <b>{firstName} compares volunteers</b>
                    <small>{otherOffers > 0 ? `${otherOffers} other ${otherOffers === 1 ? 'person' : 'people'} also offered` : 'AI ranked you by skills, distance and rating'}</small>
                  </div>
                </div>
                <div className="queue-step">
                  <span>3</span>
                  <div>
                    <b>If chosen, exact details unlock</b>
                    <small>Address and phone number become visible to you only</small>
                  </div>
                </div>
              </div>
              <div className="card__actions">
                <Button variant="secondary" leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/volunteer/home')}>
                  Browse more requests
                </Button>
                <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => setWithdrawOpen(true)}>
                  Withdraw my offer
                </Button>
              </div>
              <p className="waiting-card__fine">
                <Lock size={13} /> While you wait, you can only see {firstName}’s first name, approximate area and the
                description above. The exact address stays hidden.
              </p>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">The request</p>
                  <h2 className="card__title">{request.title}</h2>
                </div>
                <PriorityBadge priority={request.priority} />
              </div>
              <div className="task-req-strip">
                <CategoryGlyph category={request.category} size="lg" />
                <div>
                  <b>{def.label}</b>
                  <small>
                    Posted {timeAgo(request.createdAt)} · {displayArea} · {request.scheduledFor ? `For ${formatDate(request.scheduledFor)}` : 'Flexible today'}
                  </small>
                </div>
                <span className="points-pill">+{request.pointsValue} pts</span>
              </div>
              <p className="task-desc">{request.description}</p>
              <div className="task-chips">
                {skills.map((s) => (
                  <span key={s} className={cn('skill-chip', profile.skills.includes(s) && 'skill-chip--match')}>
                    {profile.skills.includes(s) && <Check size={11} strokeWidth={3} />}
                    {s}
                  </span>
                ))}
              </div>
            </section>
          </div>

          <aside className="request-detail-side">
            <section className="card side-card">
              <h3 className="card__title">What {firstName} sees about you</h3>
              <ul className="check-list check-list--compact">
                <li>
                  <CheckCircle2 size={16} /> {profile.name} · {isStudent ? 'Student volunteer' : 'Adult volunteer'}
                </li>
                <li>
                  <CheckCircle2 size={16} /> {profile.volunteerCode} · {profile.rating}★ from {profile.tasksCompleted} tasks
                </li>
                <li>
                  <CheckCircle2 size={16} /> Your skills and the note you wrote
                </li>
                <li className="is-hidden">
                  <Lock size={16} /> Never your phone number or email before you’re confirmed
                </li>
              </ul>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <Sparkles size={17} />
              </span>
              <div>
                <b>Why offers wait</b>
                <p>
                  HelpX AI ranks volunteers so {firstName} sees the best fits first, but a person always confirms. That
                  keeps someone in control of who comes to their door.
                </p>
              </div>
            </section>
          </aside>
        </div>

        <Modal
          open={withdrawOpen}
          onClose={() => setWithdrawOpen(false)}
          title="Withdraw your offer?"
          eyebrow="Before you’re confirmed"
          size="sm"
          footer={
            <>
              <Button variant="ghost" onClick={() => setWithdrawOpen(false)}>
                Keep my offer
              </Button>
              <Button
                variant="danger"
                leftIcon={<X size={16} />}
                onClick={() => {
                  void withdrawOffer(myOffer.id).then((res) => {
                    setWithdrawOpen(false);
                    pushToast(res.ok ? 'Your offer was withdrawn. No hard feelings.' : res.error, res.ok ? 'info' : 'error');
                  });
                }}
              >
                Withdraw offer
              </Button>
            </>
          }
        >
          <p className="modal-fine">
            {firstName} will no longer see your offer. If you change your mind while the request is still open, you can
            raise your hand again.
          </p>
        </Modal>
      </div>
    );
  }

  /* ── Closed / no longer available ─────────────────────────────── */
  if (!isOpen) {
    const closedReason =
      request.status === 'cancelled'
        ? `${firstName} cancelled this request.`
        : request.status === 'completed'
          ? 'This request has already been completed.'
          : myOffer?.status === 'declined'
            ? `${firstName} chose another volunteer for this one.`
            : myOffer?.status === 'withdrawn'
              ? 'You withdrew your offer for this request.'
              : `${firstName} confirmed another volunteer for this request.`;

    return (
      <div className="page-stack">
        <EmptyState
          icon={myOffer?.status === 'declined' ? <HeartHandshake size={26} /> : <Clock size={26} />}
          title="This request is no longer open"
          body={`${closedReason} There are plenty of other neighbours who could use a hand.`}
          action={
            <Button leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/volunteer/home')}>
              Back to nearby requests
            </Button>
          }
        />
      </div>
    );
  }

  /* ── Open request detail ──────────────────────────────────────── */
  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/volunteer/home')}>
            <ArrowLeft size={15} /> Nearby requests
          </button>
          <p className="eyebrow">
            {def.label} · {request.area}
          </p>
          <h1 className="page-title">{request.title}</h1>
        </div>
        <PriorityBadge priority={request.priority} />
      </header>

      <div className="request-detail-grid">
        <div className="request-detail-main">
          <section className="card">
            <div className="rd-top">
              <div className="rd-top__citizen">
                <span className="rd-avatar" aria-hidden>
                  {firstName[0] ?? 'N'}
                </span>
                <div>
                  <b>{request.citizenShort}</b>
                  <small>
                    Neighbour in {displayArea} · posted {timeAgo(request.createdAt)}
                  </small>
                </div>
              </div>
              <span className="pill pill--emerald">
                <ShieldCheck size={13} /> Limited details only
              </span>
            </div>

            <p className="rd-desc">{request.description}</p>

            <div className="rd-facts">
              <div className="rd-fact">
                <span className="rd-fact__icon rd-fact__icon--gold">
                  <MapPin size={18} />
                </span>
                <div>
                  <small>Approximate area</small>
                  <b>{displayArea}</b>
                  <span>{request.distanceKm} km from you</span>
                </div>
              </div>
              <div className="rd-fact">
                <span className="rd-fact__icon rd-fact__icon--emerald">
                  <Timer size={18} />
                </span>
                <div>
                  <small>When</small>
                  <b>{request.scheduledFor ? formatDate(request.scheduledFor) : request.urgency === 'critical' ? 'As soon as possible' : 'Flexible today'}</b>
                  <span>{request.scheduledFor ? formatTime(request.scheduledFor) : request.urgency === 'critical' ? 'Urgent request' : 'You can agree a time'}</span>
                </div>
              </div>
              <div className="rd-fact">
                <span className="rd-fact__icon rd-fact__icon--violet">
                  <Sparkles size={18} />
                </span>
                <div>
                  <small>Points on completion</small>
                  <b>+{request.pointsValue} points</b>
                  <span>Plus feedback bonus</span>
                </div>
              </div>
              <div className="rd-fact">
                <span className="rd-fact__icon rd-fact__icon--rose">
                  <Camera size={18} />
                </span>
                <div>
                  <small>Completion proof</small>
                  <b>{request.photoProofConsent ? 'Photo proof agreed — no faces' : 'Written note only'}</b>
                  <span>{request.photoProofConsent ? 'Citizen has consented; faces never required' : 'Citizen opted out of photos'}</span>
                </div>
              </div>
            </div>

            <div className="rd-skills">
              <div className="rd-skills__head">
                <span className="field__label">
                  <Sparkles size={15} /> Skills that would help
                </span>
                {mySkillOverlap.length > 0 ? (
                  <span className="pill pill--emerald">
                    <CheckCircle2 size={13} /> You have {mySkillOverlap.length} of {skills.length}
                  </span>
                ) : (
                  <span className="pill pill--neutral">No direct overlap — still welcome to offer</span>
                )}
              </div>
              <div className="tag-wrap">
                {skills.map((s) => (
                  <span key={s} className={cn('skill-chip', profile.skills.includes(s) && 'skill-chip--match')}>
                    {profile.skills.includes(s) && <Check size={11} strokeWidth={3} />}
                    {s}
                  </span>
                ))}
              </div>
              {mySkillOverlap.length === 0 && (
                <p className="rd-skills__hint">
                  Skills are a guide, not a gate. A kind, careful pair of hands is often all a neighbour needs.
                </p>
              )}
            </div>

            <div className="rd-map">
              <div className="rd-map__canvas">
                <AreaMap lat={request.lat} lng={request.lng} approximate showLabels={false} />
                <span className="rd-map__pin">
                  <MapPin size={14} /> Approx. {displayArea}
                </span>
              </div>
              <p className="rd-map__note">
                <Lock size={14} /> The pin shows an approximate neighbourhood, not the front door. {firstName}’s exact
                address and phone number unlock only if they confirm you.
              </p>
            </div>
          </section>

          <section className="card rd-offer-card">
            <div className="card__head">
              <div>
                <p className="eyebrow">Raise your hand</p>
                <h2 className="card__title">Express interest in this request</h2>
                <p className="card__sub">
                  {firstName} will see your verified profile, your skills and the note you write here. Nothing is
                  confirmed until they choose you.
                </p>
              </div>
              <span className="pill pill--violet">
                <Sparkles size={13} /> AI ranks, {firstName} chooses
              </span>
            </div>

            {myOffer?.status === 'withdrawn' && (
              <InlineNotice tone="neutral" icon={<Info size={17} />}>
                You withdrew your earlier offer. You can raise your hand again if you’d still like to help.
              </InlineNotice>
            )}
            {myOffer?.status === 'declined' && (
              <InlineNotice tone="warning" icon={<Info size={17} />}>
                {firstName} chose someone else earlier. If they reopen the request you can offer again.
              </InlineNotice>
            )}

            <Field
              label={`A short note for ${firstName}`}
              optional
              hint="Why are you a good fit? When could you go? Keep it friendly — and don’t share phone numbers here."
            >
              <Textarea
                rows={4}
                maxLength={240}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={`e.g. Hi! I’m ${firstName}, nearby in ${request.area} and free this evening. Happy to bring my own bags and leave everything at your door.`}
              />
            </Field>
            <div className="starter-chips">
              {[
                'I’m free and nearby — happy to help.',
                'I can come within the hour with my own supplies.',
                'I have done this before and can bring a friend if helpful.',
              ].map((q) => (
                <button
                  key={q}
                  type="button"
                  className="starter-chip"
                  onClick={() => setNote((n) => (n.trim() ? n : q))}
                >
                  {q}
                </button>
              ))}
            </div>

            <div className="rd-offer-foot">
              <Button
                size="lg"
                loading={sending}
                leftIcon={!sending ? <Send size={17} /> : undefined}
                onClick={() => void submitInterest()}
                disabled={verification.status !== 'approved'}
              >
                {sending ? 'Sending your offer…' : 'Express interest'}
              </Button>
              <span className="rd-offer-foot__note">
                <ShieldCheck size={14} /> Free to offer. {firstName} confirms. You can withdraw any time before then.
              </span>
            </div>
            {verification.status !== 'approved' && (
              <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
                Your volunteer verification isn’t approved yet.{' '}
                <Link to="/volunteer/verification" className="text-link">
                  Check your verification status
                </Link>
                .
              </InlineNotice>
            )}
          </section>
        </div>

        <aside className="request-detail-side">
          <section className="card side-card rd-privacy">
            <span className="rd-privacy__icon">
              <ShieldCheck size={20} />
            </span>
            <h3 className="card__title">Privacy, before you’re confirmed</h3>
            <ul className="privacy-check">
              <li>
                <Eye size={16} />
                <span>
                  <b>You can see</b> first name, {firstName}’s last initial, approximate area, and their description.
                </span>
              </li>
              <li>
                <Lock size={16} />
                <span>
                  <b>Hidden until confirmed</b> exact address, phone number, and any ID documents.
                </span>
              </li>
              <li>
                <Unlock size={16} />
                <span>
                  <b>If confirmed</b> only you unlock the exact address and phone number — never other volunteers.
                </span>
              </li>
            </ul>
          </section>

          <section className="card side-card">
            <h3 className="card__title">What happens next</h3>
            <ol className="journey-list journey-list--compact">
              <li>
                <span>1</span>
                <div>
                  <b>You offer to help</b>
                  <small>Your verified profile and note go to {firstName}.</small>
                </div>
              </li>
              <li>
                <span>2</span>
                <div>
                  <b>{firstName} compares volunteers</b>
                  <small>AI ranks you by skills, distance and ratings — they make the choice.</small>
                </div>
              </li>
              <li>
                <span>3</span>
                <div>
                  <b>If chosen, you’re introduced</b>
                  <small>Exact details unlock, and you can call to agree a time.</small>
                </div>
              </li>
              <li>
                <span>4</span>
                <div>
                  <b>Complete, proof, points</b>
                  <small>Add a completion photo only if {firstName} agreed, then they confirm.</small>
                </div>
              </li>
            </ol>
          </section>

          <section className="card side-card">
            <h3 className="card__title">Your offering profile</h3>
            <div className="mini-profile">
              <span className="avatar avatar--md" style={{ background: '#14634E' }} aria-hidden>
                {profile.initials}
              </span>
              <div>
                <b>{profile.name}</b>
                <small>
                  <BadgeCheck size={13} /> Verified · {profile.volunteerCode}
                </small>
              </div>
            </div>
            <div className="mini-profile__stats">
              <span>
                <Star size={13} fill="currentColor" /> {profile.rating} rating
              </span>
              <span>{profile.tasksCompleted} tasks done</span>
              <span>{isStudent ? 'Student' : 'Adult'} volunteer</span>
            </div>
            <div className="tag-wrap">
              {profile.skills.map((s) => (
                <span key={s} className={cn('skill-chip', skills.includes(s) && 'skill-chip--match')}>
                  {s}
                </span>
              ))}
            </div>
            <Link to="/volunteer/profile" className="text-link text-link--sm">
              Edit skills &amp; profile <ArrowRight size={14} />
            </Link>
          </section>

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <Info size={17} />
            </span>
            <div>
              <b>This isn’t an emergency</b>
              <p>
                SOS alerts go only to verified adult volunteers who opted in. If something is a medical emergency, the
                citizen is shown a one-tap call to 112 — never the request feed.
              </p>
            </div>
          </section>
        </aside>
      </div>

      <p className="offers-foot">
        <CalendarClock size={14} /> Other volunteers can also offer — {otherOffers === 0 ? 'be the first to raise a hand.' : `${otherOffers} ${otherOffers === 1 ? 'person has' : 'people have'} already offered.`}{' '}
        <Link to="/volunteer/home" className="text-link">
          Back to all requests
        </Link>
      </p>
    </div>
  );
}
