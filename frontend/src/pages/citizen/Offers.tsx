import { useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  CheckCircle2,
  Clock,
  Lock,
  MapPin,
  MessageCircle,
  Radar,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  Users,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { getCategory, skillLabel } from '../../data/catalog';
import { Avatar, Button, EmptyState, Field, InlineNotice, Modal, Textarea } from '../../components/ui';
import { CategoryGlyph, PriorityBadge } from '../../components/glyphs';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { Offer } from '../../types';

function ratingLine(offer: Offer): string {
  if (offer.ratingCount > 0) {
    return `${offer.rating.toFixed(1)} ★ from ${offer.ratingCount} rating${offer.ratingCount === 1 ? '' : 's'}`;
  }
  return 'New volunteer — no ratings yet';
}

function AccountTypePill({ offer }: { offer: Offer }) {
  return (
    <>
      <span className="pill pill--neutral">
        {offer.accountType === 'student' ? 'Student volunteer' : 'Adult volunteer'}
      </span>
      {offer.isMinor && <span className="pill pill--amber">Under 18 · guardian consent</span>}
    </>
  );
}

export function CitizenOffers() {
  const { id = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const request = useAppStore((s) => s.requests.find((r) => r.id === id));
  const allOffers = useAppStore((s) => s.offers);
  const offers = useMemo(
    () => allOffers.filter((o) => o.requestId === id && o.status === 'pending'),
    [allOffers, id],
  );
  const selectOffer = useAppStore((s) => s.selectOffer);
  const cancelCitizenRequest = useAppStore((s) => s.cancelCitizenRequest);
  const refreshAll = useAppStore((s) => s.refreshAll);
  const profile = useAppStore((s) => s.citizen.profile);

  const isNew = params.get('new') === '1';
  const [intro, setIntro] = useState(isNew);
  const [confirmOffer, setConfirmOffer] = useState<Offer | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [detailOffer, setDetailOffer] = useState<Offer | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelBusy, setCancelBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  // Brief "looking nearby" screen right after posting; real offers replace it as soon as they arrive.
  useEffect(() => {
    if (!intro) return;
    const t = window.setTimeout(() => setIntro(false), 2200);
    return () => window.clearTimeout(t);
  }, [intro]);

  if (!request) {
    return (
      <EmptyState
        icon={<Users size={26} />}
        title="Request not found"
        body="This request may have been removed, or it isn’t part of your account."
        action={
          <Button leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/citizen/home')}>
            Back to home
          </Button>
        }
      />
    );
  }
  if (request.status === 'assigned' || request.status === 'in_progress' || request.status === 'awaiting_confirmation') {
    return <Navigate to={`/citizen/requests/${id}/task`} replace />;
  }
  if (request.status === 'completed') {
    return <Navigate to={`/citizen/requests/${id}/complete`} replace />;
  }

  const def = getCategory(request.category);
  const neededSkills = request.requiredSkills?.length ? request.requiredSkills.map(skillLabel) : def.skills ?? [];
  const isOpen = request.status === 'open' || request.status === 'offers';

  const doConfirm = async () => {
    if (!confirmOffer || confirming) return;
    const chosen = confirmOffer;
    setConfirming(true);
    const res = await selectOffer(request.id, chosen.id);
    setConfirming(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setConfirmOffer(null);
    pushToast(
      `${chosen.volunteerName.split(' ')[0]} is confirmed. Your full name and exact address were shared with them only.`,
      'success',
    );
    navigate(`/citizen/requests/${request.id}/task`);
  };

  const submitCancel = async () => {
    setCancelBusy(true);
    const res = await cancelCitizenRequest(request.id, cancelReason);
    setCancelBusy(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setCancelOpen(false);
    pushToast('Request cancelled. No volunteer will visit.', 'info');
    navigate('/citizen/home');
  };

  const checkAgain = async () => {
    setRefreshing(true);
    await refreshAll();
    setRefreshing(false);
  };

  /* ── brief posting screen ── */
  if (intro && isOpen && offers.length === 0) {
    return (
      <div className="page-stack">
        <div className="radar-screen">
          <div className="radar" aria-hidden>
            <span className="radar__ring radar__ring--1" />
            <span className="radar__ring radar__ring--2" />
            <span className="radar__ring radar__ring--3" />
            <span className="radar__sweep" />
            <span className="radar__center">
              <Radar size={28} />
            </span>
            <span className="radar__blip radar__blip--1" />
            <span className="radar__blip radar__blip--2" />
            <span className="radar__blip radar__blip--3" />
          </div>
          <p className="eyebrow">Posted · looking for nearby volunteers</p>
          <h1>Letting verified volunteers nearby know…</h1>
          <p className="radar-screen__lede">
            “{request.title}” is now in the feed for verified volunteers near {request.area}. They only see your first
            name and approximate area — never your exact address — until you confirm someone.
          </p>
          <div className="radar-screen__chips">
            <span className="pill pill--emerald">
              <ShieldCheck size={14} /> Exact address hidden
            </span>
            <span className="pill pill--violet">
              <Sparkles size={14} /> You choose — nobody is auto-confirmed
            </span>
            <span className="pill pill--amber">
              <Clock size={14} /> Offers appear here as they arrive
            </span>
          </div>
        </div>
      </div>
    );
  }

  /* ── cancelled / closed ── */
  if (request.status === 'cancelled') {
    return (
      <div className="page-stack">
        <EmptyState
          tone="coral"
          icon={<X size={26} />}
          title="This request was cancelled"
          body={request.cancelledReason ?? 'You cancelled this request.'}
          action={
            <Button onClick={() => navigate('/citizen/requests/new')}>Start a new request</Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/home')}>
            <ArrowLeft size={15} /> Home
          </button>
          <p className="eyebrow">Volunteers interested</p>
          <h1 className="page-title">Choose who feels right</h1>
          <p className="page-lede">
            These verified volunteers raised a hand for your request. Compare their ratings, completed tasks and skills
            — nobody is confirmed until you say so.
          </p>
        </div>
        <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => setCancelOpen(true)}>
          Cancel request
        </Button>
      </header>

      <section className="offers-req-strip">
        <CategoryGlyph category={request.category} size="md" />
        <div className="offers-req-strip__copy">
          <span className="offers-req-strip__kicker">
            {def.label} · posted {timeAgo(request.createdAt)} ·{' '}
            {request.scheduledFor ? formatDate(request.scheduledFor) : 'As soon as possible'}
          </span>
          <b>{request.title}</b>
          <small>
            <MapPin size={13} /> {request.area}, New Delhi · exact address hidden
          </small>
        </div>
        <PriorityBadge priority={request.priority} />
        <div className="offers-req-strip__skills">
          {neededSkills.slice(0, 3).map((s) => (
            <span key={s} className="skill-chip">
              {s}
            </span>
          ))}
        </div>
      </section>

      <InlineNotice tone="info" icon={<ShieldCheck size={18} />} title="What happens when you confirm someone">
        Your full name and exact address are shared with that one volunteer for this task. HelpX never shares your phone
        number, date of birth or ID documents. Everyone else who offered is told the request is taken. Before you
        confirm, volunteers only see your first name and approximate area.
      </InlineNotice>

      {offers.length === 0 ? (
        <EmptyState
          icon={<Clock size={26} />}
          title={isOpen ? 'No offers yet' : 'No pending offers'}
          body={
            isOpen
              ? 'Your request is live in the feed for verified volunteers nearby. This page refreshes on its own as soon as someone raises a hand.'
              : 'This request isn’t accepting new offers right now.'
          }
          action={
            isOpen ? (
              <Button
                variant="secondary"
                loading={refreshing}
                leftIcon={!refreshing ? <RefreshCw size={16} /> : undefined}
                onClick={() => void checkAgain()}
              >
                Check again
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="offers-grid">
          {offers.map((offer) => {
            const overlap = offer.skills.filter((s) => neededSkills.includes(s));
            const first = offer.volunteerName.split(' ')[0];
            return (
              <article key={offer.id} className="offer-card">
                <div className="offer-card__head">
                  <Avatar name={offer.volunteerName} initials={offer.initials} color={offer.color} size="lg" />
                  <div className="offer-card__id">
                    <h3>{offer.volunteerName}</h3>
                    <span className="offer-card__verified">
                      <BadgeCheck size={14} /> Verified volunteer
                      {offer.volunteerCode ? ` · ${offer.volunteerCode}` : ''}
                    </span>
                    <div className="offer-card__stats">
                      <span>
                        <Star size={13} fill="currentColor" /> {ratingLine(offer)}
                      </span>
                      <span>
                        <CheckCircle2 size={13} /> {offer.tasksCompleted} task
                        {offer.tasksCompleted === 1 ? '' : 's'} completed
                      </span>
                    </div>
                    <div className="vtask-card__meta" style={{ marginTop: 8 }}>
                      <AccountTypePill offer={offer} />
                    </div>
                  </div>
                </div>

                {offer.skills.length > 0 && (
                  <div className="offer-card__skills">
                    {offer.skills.map((s) => (
                      <span key={s} className={cn('skill-chip', overlap.includes(s) && 'skill-chip--match')}>
                        {overlap.includes(s) && <Check size={11} strokeWidth={3} />}
                        {s}
                      </span>
                    ))}
                  </div>
                )}

                {offer.verifiedQualifications.length > 0 && (
                  <p className="offer-card__bio">
                    <ShieldCheck size={14} /> Verified qualification
                    {offer.verifiedQualifications.length > 1 ? 's' : ''}: {offer.verifiedQualifications.join(', ')}
                  </p>
                )}

                {offer.message && (
                  <blockquote className="offer-card__note">
                    <MessageCircle size={15} /> “{offer.message}”
                  </blockquote>
                )}

                <div className="offer-card__foot">
                  <button type="button" className="text-link text-link--sm" onClick={() => setDetailOffer(offer)}>
                    View profile details
                  </button>
                  <Button
                    variant="primary"
                    rightIcon={<ArrowRight size={16} />}
                    onClick={() => setConfirmOffer(offer)}
                  >
                    Confirm {first}
                  </Button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <p className="offers-foot">
        <Lock size={14} /> Not ready to choose? Your request stays open and you’ll get a notification if someone new
        raises a hand. <Link to="/citizen/home" className="text-link">Back to home</Link>
      </p>

      {/* Profile modal */}
      <Modal
        open={Boolean(detailOffer)}
        onClose={() => setDetailOffer(null)}
        title={detailOffer?.volunteerName}
        eyebrow="Volunteer who offered"
        size="md"
        footer={
          detailOffer ? (
            <>
              <Button variant="ghost" onClick={() => setDetailOffer(null)}>
                Close
              </Button>
              <Button
                rightIcon={<ArrowRight size={16} />}
                onClick={() => {
                  setConfirmOffer(detailOffer);
                  setDetailOffer(null);
                }}
              >
                Choose {detailOffer.volunteerName.split(' ')[0]}
              </Button>
            </>
          ) : undefined
        }
      >
        {detailOffer && (
          <div className="offer-modal">
            <div className="offer-modal__head">
              <Avatar name={detailOffer.volunteerName} initials={detailOffer.initials} color={detailOffer.color} size="xl" />
              <div>
                <p className="offer-modal__meta">
                  <BadgeCheck size={14} /> Verified volunteer
                  {detailOffer.volunteerCode ? ` · ${detailOffer.volunteerCode}` : ''}
                </p>
                <div className="offer-modal__stats">
                  <span>
                    <Star size={14} fill="currentColor" /> {ratingLine(detailOffer)}
                  </span>
                  <span>
                    <CheckCircle2 size={14} /> {detailOffer.tasksCompleted} completed task
                    {detailOffer.tasksCompleted === 1 ? '' : 's'}
                  </span>
                </div>
                <div className="vtask-card__meta" style={{ marginTop: 8 }}>
                  <AccountTypePill offer={detailOffer} />
                </div>
              </div>
            </div>

            {detailOffer.isMinor && (
              <InlineNotice tone="warning" icon={<ShieldCheck size={16} />} title="Under 18">
                This volunteer is a minor with guardian consent on file and helps with everyday requests only.
              </InlineNotice>
            )}

            <div className="offer-modal__block">
              <span className="offer-card__label">Skills</span>
              <div className="tag-wrap">
                {detailOffer.skills.length > 0 ? (
                  detailOffer.skills.map((s) => (
                    <span key={s} className="skill-chip">
                      {s}
                    </span>
                  ))
                ) : (
                  <span className="muted">No skills listed</span>
                )}
              </div>
            </div>

            {detailOffer.verifiedQualifications.length > 0 && (
              <div className="offer-modal__block">
                <span className="offer-card__label">Verified qualifications</span>
                <div className="tag-wrap">
                  {detailOffer.verifiedQualifications.map((q) => (
                    <span key={q} className="skill-chip skill-chip--match">
                      <ShieldCheck size={11} /> {q}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {detailOffer.message && (
              <div className="offer-modal__block">
                <span className="offer-card__label">Their note to you</span>
                <blockquote className="offer-card__note">
                  <MessageCircle size={15} /> “{detailOffer.message}”
                </blockquote>
              </div>
            )}

            <div className="offer-modal__block">
              <span className="offer-card__label">What they’ll be able to see after you confirm</span>
              <ul className="offer-modal__share">
                <li>
                  <Check size={14} /> Your full name and exact address — for this task only
                </li>
                <li>
                  <X size={14} /> Your phone number, date of birth and ID documents — never shared by HelpX
                </li>
              </ul>
            </div>
          </div>
        )}
      </Modal>

      {/* Confirm modal */}
      <Modal
        open={Boolean(confirmOffer)}
        onClose={() => (confirming ? undefined : setConfirmOffer(null))}
        title={confirmOffer ? `Confirm ${confirmOffer.volunteerName.split(' ')[0]}?` : ''}
        eyebrow="One last check"
        size="md"
        footer={
          confirmOffer ? (
            <>
              <Button variant="ghost" onClick={() => setConfirmOffer(null)} disabled={confirming}>
                Not yet
              </Button>
              <Button loading={confirming} leftIcon={!confirming ? <Check size={17} /> : undefined} onClick={() => void doConfirm()}>
                {confirming ? 'Confirming…' : `Yes, confirm ${confirmOffer.volunteerName.split(' ')[0]}`}
              </Button>
            </>
          ) : undefined
        }
      >
        {confirmOffer && (
          <div className="confirm-share">
            <div className="confirm-share__person">
              <Avatar name={confirmOffer.volunteerName} initials={confirmOffer.initials} color={confirmOffer.color} size="lg" />
              <div>
                <b>{confirmOffer.volunteerName}</b>
                <small>
                  {confirmOffer.volunteerCode ? `${confirmOffer.volunteerCode} · ` : ''}
                  {confirmOffer.ratingCount > 0
                    ? `${confirmOffer.rating.toFixed(1)}★ (${confirmOffer.ratingCount})`
                    : 'New volunteer'}{' '}
                  · {confirmOffer.tasksCompleted} task{confirmOffer.tasksCompleted === 1 ? '' : 's'}
                </small>
              </div>
              <span className="pill pill--emerald">
                <BadgeCheck size={13} /> Verified
              </span>
            </div>
            <p className="confirm-share__lead">
              Confirming tells {confirmOffer.volunteerName.split(' ')[0]} they’re your volunteer and shares the details
              below with them. Nobody else receives these details.
            </p>
            <div className="confirm-share__grid">
              <div className="confirm-share__item confirm-share__item--share">
                <span className="confirm-share__icon">
                  <MapPin size={18} />
                </span>
                <div>
                  <small>Shared · exact address</small>
                  <b>{request.exactAddress || request.area}</b>
                </div>
              </div>
              <div className="confirm-share__item confirm-share__item--share">
                <span className="confirm-share__icon">
                  <CheckCircle2 size={18} />
                </span>
                <div>
                  <small>Shared · full name</small>
                  <b>{profile.name || 'Your registered name'}</b>
                </div>
              </div>
              <div className="confirm-share__item confirm-share__item--hide">
                <span className="confirm-share__icon">
                  <Lock size={18} />
                </span>
                <div>
                  <small>Not shared · phone number</small>
                  <b>HelpX doesn’t pass phone numbers between citizens and volunteers</b>
                </div>
              </div>
              <div className="confirm-share__item confirm-share__item--hide">
                <span className="confirm-share__icon">
                  <Lock size={18} />
                </span>
                <div>
                  <small>Never shared</small>
                  <b>Your ID documents and date of birth</b>
                </div>
              </div>
            </div>
            {offers.length > 1 && (
              <div className="confirm-share__others">
                <AlertTriangle size={15} /> {offers.length - 1} other volunteer{offers.length - 1 === 1 ? '' : 's'} will
                be told the request is taken.
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Cancel modal */}
      <Modal
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancel this request?"
        eyebrow="Nothing is shared until you confirm"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCancelOpen(false)}>
              Keep request
            </Button>
            <Button
              variant="danger"
              loading={cancelBusy}
              disabled={cancelReason.trim().length < 5 || cancelBusy}
              onClick={() => void submitCancel()}
            >
              Cancel request
            </Button>
          </>
        }
      >
        <Field label="Why are you cancelling?" hint="At least 5 characters. Kept with the request for volunteers and the safety team.">
          <Textarea
            rows={3}
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
            placeholder="e.g. My cousin is coming over to help instead."
          />
        </Field>
      </Modal>
    </div>
  );
}
