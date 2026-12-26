import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  CheckCircle2,
  Clock,
  HeartHandshake,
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
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { AREAS, SOS_CATEGORIES, sosCategoryLabel } from '../../data/catalog';
import { Avatar, Button, Field, InlineNotice, Textarea } from '../../components/ui';
import { SOSGlyph } from '../../components/glyphs';
import { AreaMap } from '../../components/MapPicker';
import { cn, formatElapsed, formatTime, telHref, timeAgo } from '../../lib/utils';
import type { SosCategory } from '../../types';

export function CitizenSos() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const trustedContacts = useAppStore((s) => s.trustedContacts);
  const pendingCategory = useAppStore((s) => s.pendingSosCategory);
  const pendingDescription = useAppStore((s) => s.pendingSosDescription);
  const createSos = useAppStore((s) => s.createSos);
  const cancelSos = useAppStore((s) => s.cancelSos);
  const setPendingSos = useAppStore((s) => s.setPendingSos);
  const profile = useAppStore((s) => s.citizen.profile);

  const [category, setCategory] = useState<SosCategory>(pendingCategory ?? 'medical');
  const [description, setDescription] = useState(pendingDescription ?? '');
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [now, setNow] = useState(Date.now());

  const active = useMemo(
    () =>
      sosAlerts
        .filter((a) => a.isSelfCitizen && ['alerting', 'acknowledged', 'escalated'].includes(a.status))
        .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())[0],
    [sosAlerts],
  );
  const past = useMemo(
    () =>
      sosAlerts
        .filter((a) => a.isSelfCitizen && ['resolved', 'canceled', 'expired'].includes(a.status))
        .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()),
    [sosAlerts],
  );

  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [active]);

  useEffect(() => {
    if (pendingCategory) {
      setCategory(pendingCategory);
      if (pendingDescription) setDescription(pendingDescription);
    }
  }, [pendingCategory, pendingDescription]);

  const elapsed = active ? Math.max(0, Math.floor((now - new Date(active.createdAt).getTime()) / 1000)) : 0;
  // The citizen SOS record exposes only the acknowledging volunteer's account id — never their name or phone.
  const acknowledged = Boolean(active?.acknowledgedBy || active?.acknowledgedAt);
  const alerted = active?.alertsQueued ?? active?.recipients.length ?? 0;
  const emergencyNumber = active?.officialEmergencyNumber || '112';
  const baseArea = AREAS.find((a) => profile.area && a.name.toLowerCase() === profile.area.toLowerCase()) ?? AREAS[0];
  const myArea = profile.area || baseArea.name;

  const events = active
    ? [
        { id: 'created', at: active.createdAt, label: 'SOS raised', detail: active.description || undefined },
        ...(active.escalatedAt ? [{ id: 'escalated', at: active.escalatedAt, label: 'Escalated to the HelpX safety team' }] : []),
        ...(active.acknowledgedAt
          ? [
              {
                id: 'acked',
                at: active.acknowledgedAt,
                label: 'A verified adult volunteer acknowledged',
                detail: 'They can now see your exact location until the alert closes.',
              },
            ]
          : []),
        ...(active.authoritiesAt
          ? [
              {
                id: 'authorities',
                at: active.authoritiesAt,
                label: 'Authorities contacted — logged by a HelpX admin',
                detail: active.authoritiesNote,
              },
            ]
          : []),
        ...(active.resolvedAt ? [{ id: 'resolved', at: active.resolvedAt, label: 'Closed by the HelpX safety team' }] : []),
      ].sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime())
    : [];

  const send = async () => {
    setSending(true);
    setError(null);
    const res = await createSos({ category, description });
    setSending(false);
    setNow(Date.now());
    if (!res.ok) {
      setError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast('SOS alert sent to verified adult volunteers nearby.', 'success');
  };

  return (
    <div className="page-stack sos-page">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/home')}>
            <ArrowLeft size={15} /> Home
          </button>
          <p className="eyebrow eyebrow--coral">Emergency SOS</p>
          <h1 className="page-title">{active ? (acknowledged ? 'A volunteer is responding' : 'Your alert is live') : 'Get help right now'}</h1>
        </div>
        <span className="sos-112-badge">
          <PhoneCall size={15} /> Emergency? Dial 112
        </span>
      </header>

      {/* ── Always-visible 112 card ─────────────────────────────── */}
      <section className="call112" aria-label="Call emergency services">
        <div className="call112__copy">
          <p className="call112__eyebrow">
            <Siren size={15} /> Step 1 · if there is danger to life
          </p>
          <h2>Call 112. It’s free and works on any phone.</h2>
          <p>
            HelpX volunteers are neighbours, not emergency responders.{' '}
            <b>Nobody from HelpX calls the police, ambulance or fire service for you.</b> Dialling 112 is the only way
            to reach them — tap the button and tell them your address.
          </p>
        </div>
        <div className="call112__action">
          <a href="tel:112" className="btn btn--coral btn--xl btn--block">
            <span className="btn__icon">
              <PhoneCall size={26} />
            </span>
            <span className="btn__label">
              <small>Tap to call</small>
              112
            </span>
          </a>
          <span className="call112__fine">Ambulance · Police · Fire · Women’s helpline</span>
        </div>
      </section>

      {!active && (
        <>
          {pendingCategory && (
            <InlineNotice tone="danger" icon={<AlertTriangle size={18} />} title="We did not send this to volunteer matching">
              Your description sounded like an emergency, so it isn’t waiting for offers. Call 112 above. If you’d still
              like a nearby adult volunteer to come, check the details and send an SOS below.
            </InlineNotice>
          )}

          <div className="sos-grid">
            <section className="card sos-form-card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Step 2 · alert nearby volunteers</p>
                  <h2 className="card__title">Send an SOS alert</h2>
                  <p className="card__sub">
                    Verified adult volunteers near you who have opted in to SOS alerts will be alerted. They see your
                    first name, the category and your approximate area until one acknowledges.
                  </p>
                </div>
              </div>

              <Field label="What kind of emergency is it?">
                <div className="sos-cat-grid" role="radiogroup" aria-label="Emergency category">
                  {SOS_CATEGORIES.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      role="radio"
                      aria-checked={category === c.id}
                      className={cn('sos-cat', category === c.id && 'is-selected')}
                      onClick={() => setCategory(c.id)}
                    >
                      <SOSGlyph category={c.id} size="sm" />
                      <span>
                        <b>{c.label}</b>
                        <small>{c.hint}</small>
                      </span>
                      <span className="sos-cat__radio">{category === c.id && <span />}</span>
                    </button>
                  ))}
                </div>
              </Field>

              <Field
                label="Anything a neighbour should know before they arrive?"
                optional
                hint="For example: “door is open”, “I’m in the park near the gate”, “I’m with my father”. Keep it short."
              >
                <Textarea
                  rows={3}
                  value={description}
                  maxLength={220}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Briefly describe what’s happening and where you’ll be…"
                />
              </Field>

              <div className="sos-location">
                <div className="sos-location__map">
                  <AreaMap lat={baseArea.lat} lng={baseArea.lng} approximate showLabels={false} />
                </div>
                <div className="sos-location__copy">
                  <span className="field__label">Your location</span>
                  <b>
                    <MapPin size={15} /> {myArea}, New Delhi
                  </b>
                  <small>Approximate map · the alert uses your saved profile area and address</small>
                  <p>
                    <ShieldCheck size={14} /> Exact location unlocks only for the volunteer who acknowledges. HelpX
                    never shares your phone number with volunteers.
                  </p>
                </div>
              </div>

              <div className="sos-contacts">
                <div className="sos-contacts__head">
                  <span className="field__label">
                    <Users size={15} /> Trusted contacts recorded with this alert
                  </span>
                  <Link to="/citizen/profile" className="text-link text-link--sm">
                    Manage
                  </Link>
                </div>
                {trustedContacts.length === 0 ? (
                  <p className="card__sub">No trusted contacts added yet. You can add up to 5 in Profile &amp; settings.</p>
                ) : (
                  <ul className="sos-contacts__list">
                    {trustedContacts.map((c) => (
                      <li key={c.id}>
                        <Avatar name={c.name} color="#7A6A54" size="xs" />
                        <span>
                          <b>{c.name}</b> <small>{c.relation}</small>
                        </span>
                        <span className="pill pill--neutral">{c.phone}</span>
                      </li>
                    ))}
                  </ul>
                )}
                <p className="sos-contacts__note">
                  <Info size={13} /> HelpX does not send SMS or calls to your trusted contacts. They stay attached to
                  your alert record for admins and responders; call them directly from this page if you need them.
                </p>
              </div>

              {error && <InlineNotice tone="danger">{error}</InlineNotice>}

              <div className="sos-send">
                <Button variant="danger" size="lg" block loading={sending} leftIcon={!sending ? <Siren size={19} /> : undefined} onClick={() => void send()}>
                  {sending ? 'Alerting volunteers…' : 'Send SOS alert to nearby volunteers'}
                </Button>
                <p className="sos-send__fine">
                  Use this for real urgency — for non-emergencies,{' '}
                  <Link to="/citizen/requests/new" className="text-link">
                    request help instead
                  </Link>
                  .
                </p>
              </div>
            </section>

            <aside className="sos-side">
              <section className="card side-card">
                <h3 className="card__title">What happens when you tap send</h3>
                <ol className="journey-list journey-list--compact">
                  <li>
                    <span>1</span>
                    <div>
                      <b>Opted-in adult volunteers nearby alerted</b>
                      <small>Only verified adult volunteers who opted in — never students.</small>
                    </div>
                  </li>
                  <li>
                    <span>2</span>
                    <div>
                      <b>They see limited info</b>
                      <small>First name, emergency type, approximate area — nothing more.</small>
                    </div>
                  </li>
                  <li>
                    <span>3</span>
                    <div>
                      <b>A responder unlocks details</b>
                      <small>If one acknowledges, they see your exact location. HelpX doesn’t share phone numbers.</small>
                    </div>
                  </li>
                  <li>
                    <span>4</span>
                    <div>
                      <b>You close the alert when safe</b>
                      <small>An admin also monitors live SOS alerts in the console.</small>
                    </div>
                  </li>
                </ol>
              </section>

              <section className="card side-card side-card--sos">
                <div className="side-card__sos-head">
                  <span className="side-card__sos-icon">
                    <ShieldAlert size={18} />
                  </span>
                  <h3 className="card__title">Honest promise</h3>
                </div>
                <p>
                  HelpX never says “police notified” or “ambulance on the way” — because we can’t dispatch them. An
                  admin can only log that <em>you or they</em> contacted the authorities, and that note appears here
                  with a timestamp.
                </p>
              </section>

              {past.length > 0 && (
                <section className="card side-card">
                  <h3 className="card__title">
                    <History size={16} /> Your past SOS alerts
                  </h3>
                  <ul className="sos-past">
                    {past.map((p) => (
                      <li key={p.id}>
                        <span className="sos-past__icon">
                          <SOSGlyph category={p.category} size="sm" />
                        </span>
                        <div>
                          <b>{sosCategoryLabel(p.category)}</b>
                          <small>
                            {timeAgo(p.createdAt)} ·{' '}
                            {p.status === 'canceled'
                              ? 'Closed by you'
                              : p.status === 'expired'
                                ? 'Expired'
                                : p.resolvedAt
                                  ? `Resolved ${timeAgo(p.resolvedAt)}`
                                  : 'Resolved'}
                          </small>
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </aside>
          </div>
        </>
      )}

      {/* ── Active alert view ───────────────────────────────────── */}
      {active && (
        <div className="sos-live-grid">
          <div className="sos-live-main">
            <section className={cn('sos-live-card', acknowledged && 'is-acked')}>
              <div className="sos-live-card__top">
                <div className="sos-live-card__pulse">
                  <span className="sos-live-card__pulse-ring" />
                  <SOSGlyph category={active.category} size="lg" />
                </div>
                <div className="sos-live-card__head">
                  <span className="pill pill--coral pill--lg">
                    <span className="live-dot live-dot--white" /> {acknowledged ? 'Volunteer responding' : 'Alerting volunteers'} · {formatElapsed(elapsed)}
                  </span>
                  <h2>{sosCategoryLabel(active.category)} emergency</h2>
                  <p>
                    Raised at {formatTime(active.createdAt)} · {active.area}, New Delhi
                  </p>
                </div>
              </div>

              {active.description && <p className="sos-live-card__desc">“{active.description}”</p>}

              {!acknowledged ? (
                <div className="sos-waiting">
                  <span className="sos-waiting__dots" aria-hidden>
                    <span />
                    <span />
                    <span />
                  </span>
                  <div>
                    <b>Waiting for a volunteer to acknowledge…</b>
                    <p>
                      {alerted > 0
                        ? `${alerted} opted-in verified adult volunteer${alerted === 1 ? ' was' : 's were'} alerted when you sent this. Stay on this screen — it updates as soon as someone acknowledges.`
                        : 'No opted-in adult volunteers were in range when you sent this alert. Call 112 now if you are in danger.'}
                    </p>
                  </div>
                </div>
              ) : (
                <div className="responder-card">
                  <div className="responder-card__top">
                    <span className="pill pill--emerald">
                      <CheckCircle2 size={14} /> Acknowledged {active.acknowledgedAt ? timeAgo(active.acknowledgedAt) : 'just now'}
                    </span>
                    <span className="pill pill--neutral">Exact location shared with responder</span>
                  </div>
                  <div className="responder-card__person">
                    <Avatar name="Volunteer" color="#14634E" size="xl" />
                    <div>
                      <h3>A verified adult volunteer is responding</h3>
                      <p>
                        <BadgeCheck size={14} /> They acknowledged your alert and can now see your exact location.
                      </p>
                      <span className="responder-card__promise">
                        HelpX doesn’t show the volunteer’s name or phone number here, and doesn’t share your phone
                        number with them. If you’re in danger, call {emergencyNumber}.
                      </span>
                    </div>
                  </div>
                  <div className="responder-card__actions">
                    <a href={`tel:${emergencyNumber}`} className="btn btn--coral btn--lg">
                      <span className="btn__icon">
                        <PhoneCall size={18} />
                      </span>
                      <span className="btn__label">Call {emergencyNumber} now</span>
                    </a>
                  </div>
                </div>
              )}

              {active.authoritiesNotified ? (
                <div className="authorities-log">
                  <span className="authorities-log__icon">
                    <ShieldAlert size={19} />
                  </span>
                  <div>
                    <b>Authorities contacted · logged by a HelpX admin</b>
                    <p>{active.authoritiesNote}</p>
                    <small>
                      Logged {active.authoritiesAt ? `${timeAgo(active.authoritiesAt)} at ${formatTime(active.authoritiesAt)}` : ''}. This is a manual note — HelpX systems never
                      call emergency services automatically.
                    </small>
                  </div>
                </div>
              ) : (
                <div className="authorities-quiet">
                  <Info size={16} />
                  <p>
                    <b>No emergency service has been contacted by HelpX.</b> If you need the police, ambulance or fire
                    service, call 112 yourself. Only an admin can add a note here after someone has spoken to the
                    authorities.
                  </p>
                </div>
              )}

              <div className="sos-live-card__foot">
                {!confirmCancel ? (
                  <Button variant="ghost" leftIcon={<X size={16} />} onClick={() => setConfirmCancel(true)}>
                    I’m safe now — close this alert
                  </Button>
                ) : (
                  <div className="sos-confirm-close">
                    <span>
                      <b>Close this alert?</b> Volunteers who were alerted will see that it’s closed.
                    </span>
                    <Button variant="ghost" size="sm" onClick={() => setConfirmCancel(false)}>
                      Keep it open
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      leftIcon={<CheckCircle2 size={15} />}
                      onClick={() => {
                        void (async () => {
                          const res = await cancelSos(active.id);
                          if (!res.ok) {
                            pushToast(res.error, 'error');
                            return;
                          }
                          setConfirmCancel(false);
                          setPendingSos(null, null);
                          pushToast('SOS closed. Glad you’re safe.', 'success');
                        })();
                      }}
                    >
                      Yes, I’m safe
                    </Button>
                  </div>
                )}
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Who’s been alerted</p>
                  <h2 className="card__title">Nearby verified adult volunteers</h2>
                  <p className="card__sub">
                    Only adult volunteers who opted in to SOS alerts. Student volunteers never receive SOS alerts.
                  </p>
                </div>
                <span className="pill pill--neutral">
                  <Radio size={13} /> {alerted} alerted
                </span>
              </div>
              <p className="card__sub">
                {acknowledged
                  ? 'A volunteer has acknowledged your alert. Their name and number stay off this screen — call 112 if you are in danger.'
                  : alerted > 0
                    ? 'Volunteers’ names stay private unless one chooses to respond. This page updates as soon as someone acknowledges.'
                    : 'No opted-in adult volunteers were in range when you sent this alert.'}
              </p>
              <p className="responder-list__note">
                <ShieldCheck size={14} /> HelpX does not share your phone number with volunteers. They only see your
                first name, “{sosCategoryLabel(active.category)}” and “{active.area}” until one acknowledges — then that
                volunteer sees your exact location.
              </p>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Live record</p>
                  <h2 className="card__title">What’s happening, step by step</h2>
                </div>
              </div>
              <ol className="activity-log">
                {events
                  .slice()
                  .reverse()
                  .map((e) => (
                    <li key={e.id}>
                      <span className="activity-log__dot activity-log__dot--system" />
                      <div>
                        <b>{e.label}</b>
                        {e.detail && <p>{e.detail}</p>}
                        <small>
                          {formatTime(e.at)} · {timeAgo(e.at)}
                        </small>
                      </div>
                    </li>
                  ))}
              </ol>
            </section>
          </div>

          <aside className="sos-live-side">
            <section className="card side-card">
              <h3 className="card__title">
                {acknowledged ? 'Your exact location (shared with responder)' : 'Your exact location (not shared yet)'}
              </h3>
              <div className="sos-live-map">
                <AreaMap lat={active.lat} lng={active.lng} />
              </div>
              <p className="sos-live-address">
                <MapPin size={15} /> {active.exactAddress}, {active.area}
              </p>
              <p className="side-card__fine">
                <ShieldCheck size={13} />{' '}
                {acknowledged
                  ? 'Shared only with the volunteer who acknowledged your alert.'
                  : 'Not shared with any volunteer yet — it unlocks when one acknowledges.'}
              </p>
            </section>

            <section className="card side-card">
              <div className="side-card__head">
                <h3 className="card__title">Trusted contacts</h3>
                <span className="pill pill--neutral">{trustedContacts.length} on file</span>
              </div>
              <ul className="contact-mini-list">
                {trustedContacts.map((c) => (
                  <li key={c.id}>
                    <Avatar name={c.name} color="#7A6A54" size="sm" />
                    <div>
                      <b>{c.name}</b>
                      <small>
                        {c.relation} · {c.phone}
                      </small>
                    </div>
                    <a href={telHref(c.phone)} className="icon-btn icon-btn--soft icon-btn--sm" aria-label={`Call ${c.name}`}>
                      <Phone size={15} />
                    </a>
                  </li>
                ))}
              </ul>
              <p className="side-card__fine">
                <Info size={13} /> HelpX does not send SMS or calls to your trusted contacts. Use the call buttons to
                reach them yourself — tell them where you are.
              </p>
            </section>

            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <HeartHandshake size={17} />
              </span>
              <div>
                <b>While you wait</b>
                <p>
                  Move to a well-lit place with people if you can, unlock your door if it’s safe, and keep your phone
                  nearby. HelpX doesn’t pass phone numbers between citizens and volunteers — call 112 if you’re in
                  danger.
                </p>
              </div>
            </section>

            <section className="card side-card side-card--sos">
              <div className="side-card__sos-head">
                <span className="side-card__sos-icon">
                  <Siren size={18} />
                </span>
                <h3 className="card__title">Still in danger?</h3>
              </div>
              <p>Don’t wait for a volunteer. Call {emergencyNumber} now — it works even if you have no balance.</p>
              <a href="tel:112" className="btn btn--coral btn--lg btn--block">
                <span className="btn__icon">
                  <PhoneCall size={19} />
                </span>
                <span className="btn__label">Call 112 now</span>
              </a>
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}
