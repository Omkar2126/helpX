import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock, MapPin, PhoneCall, ShieldCheck, Siren, Sparkles } from 'lucide-react';
import { useAppStore } from '../store/useAppStore';
import { useToastStore } from '../store/useToast';
import { getCategory, PRIORITY_ORDER, sosCategoryLabel } from '../data/catalog';
import { Avatar, Button, Modal } from './ui';
import { CategoryGlyph, PriorityBadge, SOSGlyph } from './glyphs';
import { AreaMap } from './MapPicker';
import { errorMessage } from '../lib/api';
import { formatElapsed, timeAgo } from '../lib/utils';

export function AlertPopup() {
  const location = useLocation();
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const volunteer = useAppStore((s) => s.volunteer);
  const requests = useAppStore((s) => s.requests);
  const offers = useAppStore((s) => s.offers);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const dismissed = useAppStore((s) => s.dismissedAlerts);
  const dismissAlert = useAppStore((s) => s.dismissAlert);
  const acknowledgeSos = useAppStore((s) => s.acknowledgeSos);

  const [ackedRecipientId, setAckedRecipientId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);

  const isHome = location.pathname === '/volunteer/home';
  const isAdult = volunteer.profile.accountType !== 'student';
  const eligible =
    volunteer.signedIn && volunteer.profile.available && volunteer.verification.status === 'approved' && isAdult;

  useEffect(() => {
    if (!isHome || !eligible) return;
    const t = window.setInterval(() => setTick((v) => v + 1), 1000);
    return () => window.clearInterval(t);
  }, [isHome, eligible]);

  if (!isHome || !eligible) return null;

  // SOS alerts are reserved for verified, available, opted-in adult volunteers; students never receive them.
  const pendingSos = sosAlerts
    .filter(
      (a) =>
        a.status === 'alerting' &&
        a.recipientStatus !== 'acknowledged' &&
        a.recipientStatus !== 'expired' &&
        Boolean(a.recipientId || a.id) &&
        !dismissed.includes(`sos:${a.recipientId ?? a.id}`),
    )
    .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());

  const ackedAlert = ackedRecipientId
    ? sosAlerts.find((a) => (a.recipientId ?? a.id) === ackedRecipientId)
    : undefined;

  const feed = requests
    .filter((r) => {
      if (r.source !== 'feed') return false;
      if (!['open', 'offers'].includes(r.status)) return false;
      if (dismissed.includes(`req:${r.id}`)) return false;
      if (location.pathname === `/volunteer/requests/${r.id}`) return false;
      const selfOffer = offers.find((o) => o.requestId === r.id && (o.isSelf || o.volunteerId === volunteer.profile.id));
      if (selfOffer && selfOffer.status !== 'withdrawn' && selfOffer.status !== 'declined' && selfOffer.status !== 'expired') return false;
      return true;
    })
    .sort((a, b) => {
      const p = PRIORITY_ORDER[b.priority] - PRIORITY_ORDER[a.priority];
      if (p !== 0) return p;
      return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
    });

  const currentSos = ackedAlert ?? pendingSos[0];
  const currentRequest = !currentSos ? feed[0] : undefined;
  const open = Boolean(currentSos || currentRequest);
  void tick; // Re-render each second while the popup is open so elapsed timers stay live.

  if (!open) return null;

  const sosKey = currentSos ? currentSos.recipientId ?? currentSos.id : '';
  const close = () => {
    if (ackedRecipientId) {
      dismissAlert(`sos:${ackedRecipientId}`);
      setAckedRecipientId(null);
    } else if (currentSos) {
      dismissAlert(`sos:${sosKey}`);
    } else if (currentRequest) {
      dismissAlert(`req:${currentRequest.id}`);
    }
  };

  /* ── SOS alert ─────────────────────────────────────────────── */
  if (currentSos) {
    const acknowledged = Boolean(ackedAlert) || currentSos.recipientStatus === 'acknowledged' || currentSos.status !== 'alerting';
    const me = currentSos.recipients[0];
    const myDistance = me?.distanceKm ?? null;
    const elapsed = Math.max(0, Math.floor((Date.now() - new Date(currentSos.createdAt).getTime()) / 1000));
    const official = currentSos.officialEmergencyNumber || '112';
    const firstName = currentSos.citizenName ? currentSos.citizenName.split(' ')[0] : 'your neighbour';

    const handleAck = async () => {
      if (!currentSos.recipientId || busy) return;
      setBusy(true);
      const res = await acknowledgeSos(currentSos.recipientId);
      setBusy(false);
      if (res.ok) {
        setAckedRecipientId(currentSos.recipientId);
        pushToast('You acknowledged the SOS. The neighbour has been told you are responding.', 'success');
      } else {
        pushToast(res.error || 'Could not acknowledge the alert.', 'error');
      }
    };

    return (
      <Modal
        open
        onClose={close}
        size="md"
        className="alert-modal alert-modal--sos"
        eyebrow={
          <span className="alert-eyebrow alert-eyebrow--sos">
            <span className="live-dot live-dot--coral" /> SOS nearby · {formatElapsed(elapsed)} ago
          </span>
        }
        title={acknowledged ? 'Thank you for responding' : 'A neighbour needs help now'}
      >
        {!acknowledged ? (
          <div className="sos-pop">
            <div className="sos-pop__hero">
              <SOSGlyph category={currentSos.category} size="lg" />
              <div>
                <p className="sos-pop__kind">{sosCategoryLabel(currentSos.category)} emergency</p>
                <p className="sos-pop__where">
                  <MapPin size={14} /> {currentSos.area}
                  {myDistance !== null ? `, approx. ${myDistance} km away` : ''}
                </p>
              </div>
            </div>
            <p className="sos-pop__lead">
              Someone nearby has raised an SOS. Before you acknowledge, you can only see their approximate area — not their name, exact
              address or phone number.
            </p>
            <ul className="sos-pop__facts">
              <li>
                <ShieldCheck size={16} /> They have been advised to call <b>{official}</b> if they are in immediate danger.
              </li>
              <li>
                <Clock size={16} /> Only acknowledge if you can head there or help coordinate right now.
              </li>
              <li>
                <CheckCircle2 size={16} /> Exact details unlock for you once you acknowledge, and for nobody else.
              </li>
            </ul>
            <div className="sos-pop__actions">
              <Button variant="ghost" onClick={close}>
                Not now
              </Button>
              <Button
                variant="danger"
                size="lg"
                leftIcon={<Siren size={18} />}
                disabled={busy}
                onClick={() => void handleAck()}
              >
                {busy ? 'Acknowledging…' : 'I can respond'}
              </Button>
            </div>
          </div>
        ) : (
          <div className="sos-pop">
            <div className="notice notice--danger">
              <span className="notice__icon">
                <CheckCircle2 size={18} />
              </span>
              <div className="notice__copy">
                <p className="notice__title">Responder details unlocked</p>
                <div className="notice__body">
                  {currentSos.citizenName
                    ? `${firstName} has been told you are responding.`
                    : 'You acknowledged this alert. Details appear as soon as the server confirms.'}{' '}
                  You can see their first name, exact location and description now.
                </div>
              </div>
            </div>
            <div className="sos-responder-card">
              <div className="sos-responder-card__top">
                <Avatar name={currentSos.citizenName || 'Neighbour'} color="#B85C45" size="lg" />
                <div>
                  <p className="sos-responder-card__name">{currentSos.citizenName || 'Neighbour'}</p>
                  <p className="sos-responder-card__meta">
                    {sosCategoryLabel(currentSos.category)} · {currentSos.area}
                  </p>
                </div>
                <span className="pill pill--coral">Exact details unlocked</span>
              </div>
              {currentSos.description && <p className="sos-responder-card__desc">“{currentSos.description}”</p>}
              <div className="sos-responder-card__address">
                <MapPin size={16} />
                <div>
                  <span>Exact location</span>
                  <b>{currentSos.exactAddress || currentSos.area}</b>
                </div>
              </div>
              <div className="sos-responder-card__map">
                <AreaMap lat={currentSos.lat} lng={currentSos.lng} showLabels={false} />
              </div>
            </div>
            <div className="sos-pop__actions">
              <Button variant="ghost" onClick={close}>
                Close
              </Button>
              <a
                className="btn btn--primary btn--lg"
                href={`tel:${official}`}
                onClick={() => pushToast(`Calling ${official} — the official emergency number.`, 'info')}
              >
                <span className="btn__icon">
                  <PhoneCall size={18} />
                </span>
                <span className="btn__label">Call {official} if it escalates</span>
              </a>
            </div>
            <p className="sos-pop__footnote">
              HelpX does not share phone numbers and does not contact emergency services automatically. If the situation escalates, call{' '}
              <b>{official}</b>.
            </p>
          </div>
        )}
      </Modal>
    );
  }

  /* ── New request match alert ───────────────────────────────── */
  if (currentRequest) {
    const def = getCategory(currentRequest.category);
    const skills = def.skills.slice(0, 4);
    return (
      <Modal
        open
        onClose={close}
        size="md"
        className="alert-modal"
        eyebrow={
          <span className="alert-eyebrow">
            <Sparkles size={14} /> New match nearby
          </span>
        }
        title="A neighbour could use your hands"
      >
        <div className="match-pop">
          <div className="match-pop__head">
            <CategoryGlyph category={currentRequest.category} size="lg" />
            <div className="match-pop__title-wrap">
              <span className="match-pop__kicker">
                {def.label} <span className="dot-sep">·</span> {timeAgo(currentRequest.createdAt)}
              </span>
              <h3>{currentRequest.title}</h3>
            </div>
            <PriorityBadge priority={currentRequest.priority} />
          </div>
          <p className="match-pop__desc">{currentRequest.description}</p>
          <div className="match-pop__meta">
            <span className="meta-chip">
              <MapPin size={14} /> {currentRequest.area}
              {typeof currentRequest.distanceKm === 'number' ? ` · ~${currentRequest.distanceKm} km` : ''}
            </span>
            <span className="meta-chip meta-chip--soft">
              <Clock size={14} /> {currentRequest.whenNeeded === 'scheduled' ? 'Scheduled' : 'Needed soon'}
            </span>
            <span className="meta-chip meta-chip--soft">
              <Sparkles size={14} /> Base {currentRequest.pointsValue} pts on completion
            </span>
          </div>
          <div className="match-pop__skills">
            {skills.map((s) => (
              <span key={s} className="skill-chip">
                {s}
              </span>
            ))}
          </div>
          <p className="match-pop__privacy">
            <ShieldCheck size={15} /> You’re seeing first name and approximate area only. Exact details are shared if the citizen confirms
            you.
          </p>
          <div className="match-pop__actions">
            <Button variant="ghost" onClick={close}>
              Not right now
            </Button>
            <Button
              variant="primary"
              size="lg"
              rightIcon={<ArrowRight size={17} />}
              onClick={() => {
                close();
                navigate(`/volunteer/requests/${currentRequest.id}`);
              }}
            >
              View request
            </Button>
          </div>
        </div>
      </Modal>
    );
  }

  return null;
}
