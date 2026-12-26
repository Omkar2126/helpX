import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  Clock,
  HeartHandshake,
  MapPin,
  PhoneCall,
  Plus,
  ShieldCheck,
  Siren,
  Sparkles,
  Star,
  UserRound,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { Avatar, Button, EmptyState } from '../../components/ui';
import { AreaMap } from '../../components/MapPicker';
import { CategoryGlyph, PriorityBadge, StatusBadge } from '../../components/glyphs';
import { getCategory } from '../../data/catalog';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { HelpRequest } from '../../types';

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

function ActiveRequestCard({ request }: { request: HelpRequest }) {
  const navigate = useNavigate();
  const volunteer = request.volunteer;
  const isOffers = request.status === 'offers' || request.status === 'open';
  const target =
    isOffers
      ? `/citizen/requests/${request.id}/offers`
      : request.status === 'awaiting_confirmation'
        ? `/citizen/requests/${request.id}/complete`
        : `/citizen/requests/${request.id}/task`;
  const allOffers = useAppStore((s) => s.offers);
  const pendingOfferList = allOffers.filter((o) => o.requestId === request.id && o.status === 'pending');
  const pendingOffers = pendingOfferList.length;

  return (
    <article className={cn('active-card', `active-card--${request.status}`)}>
      <div className="active-card__top">
        <div className="active-card__head">
          <CategoryGlyph category={request.category} size="md" />
          <div>
            <span className="active-card__kicker">{getCategory(request.category).label}</span>
            <h3>{request.title}</h3>
          </div>
        </div>
        <StatusBadge status={request.status} />
      </div>

      <div className="active-card__body">
        <div className="active-card__timeline">
          {[
            { label: 'Posted', done: true },
            {
              label: isOffers ? 'Volunteers interested' : 'Confirmed',
              done: !isOffers,
              current: isOffers,
            },
            {
              label: request.status === 'in_progress' ? 'On the way' : 'Help in progress',
              done: ['in_progress', 'awaiting_confirmation', 'completed'].includes(request.status),
              current: request.status === 'in_progress' || request.status === 'assigned',
            },
            {
              label: 'Confirm & review',
              done: request.status === 'completed',
              current: request.status === 'awaiting_confirmation',
            },
          ].map((s, i, arr) => (
            <div key={s.label} className={cn('mini-step', s.done && 'is-done', s.current && 'is-current')}>
              <span className="mini-step__dot">{s.done ? <CheckCircle2 size={13} /> : null}</span>
              <span className="mini-step__label">{s.label}</span>
              {i < arr.length - 1 && <span className="mini-step__line" />}
            </div>
          ))}
        </div>

        {volunteer && !isOffers && (
          <div className="active-card__volunteer">
            <Avatar name={volunteer.name} color={volunteer.color} size="md" />
            <div>
              <b>{volunteer.name}</b>
              <small>
                <Star size={12} fill="currentColor" /> {volunteer.rating} · {volunteer.tasksCompleted} tasks
                {volunteer.distanceKm != null ? ` · ${volunteer.distanceKm} km away` : ''}
              </small>
            </div>
            <span className="pill pill--emerald">
              <ShieldCheck size={13} /> {volunteer.code}
            </span>
          </div>
        )}

        {isOffers && (
          <div className="active-card__offers">
            <span className="avatar-stack">
              {pendingOfferList.slice(0, 3).map((o) => (
                <Avatar key={o.id} name={o.volunteerName} color={o.color} size="sm" />
              ))}
            </span>
            <p>
              <b>{pendingOffers || 3} volunteers</b> are ready to help. Compare skills, distance and ratings — then
              choose who feels right.
            </p>
          </div>
        )}

        {request.status === 'awaiting_confirmation' && (
          <div className="active-card__callout">
            <CheckCircle2 size={17} />
            <span>
              <b>The work is marked as finished.</b> Review {request.photoProofConsent ? 'the completion photo' : 'the volunteer’s note'} and confirm.
            </span>
          </div>
        )}

        {request.status === 'assigned' && (
          <div className="active-card__callout">
            <Clock size={17} />
            <span>
              <b>{volunteer?.name.split(' ')[0] ?? 'Your volunteer'} has confirmed.</b> They can now see your address and phone number.
            </span>
          </div>
        )}
        {request.status === 'in_progress' && (
          <div className="active-card__callout active-card__callout--emerald">
            <HeartHandshake size={17} />
            <span>
              <b>{volunteer?.name.split(' ')[0] ?? 'Your volunteer'} is on the way.</b> You’ll get a notification the moment they mark the work finished.
            </span>
          </div>
        )}
      </div>

      <footer className="active-card__foot">
        <span className="active-card__meta">
          <MapPin size={14} /> {request.area} · shared with {volunteer ? volunteer.name.split(' ')[0] : 'confirmed volunteers only'}
        </span>
        <Button
          variant={request.status === 'awaiting_confirmation' ? 'gold' : 'primary'}
          rightIcon={<ArrowRight size={16} />}
          onClick={() => navigate(target)}
        >
          {isOffers ? 'See volunteers' : request.status === 'awaiting_confirmation' ? 'Review & confirm' : 'View task'}
        </Button>
      </footer>
    </article>
  );
}

export function CitizenHome() {
  const navigate = useNavigate();
  const profile = useAppStore((s) => s.citizen.profile);
  const requests = useAppStore((s) => s.requests);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const notifications = useAppStore((s) => s.notifications);
  const contacts = useAppStore((s) => s.trustedContacts);

  const myRequests = requests.filter((r) => r.citizenId === 'c-self' && r.source !== 'feed');
  const active = myRequests
    .filter((r) => ['open', 'offers', 'assigned', 'in_progress', 'awaiting_confirmation'].includes(r.status))
    .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())[0];
  const history = myRequests
    .filter((r) => !['open', 'offers', 'assigned', 'in_progress', 'awaiting_confirmation'].includes(r.status))
    .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());
  const activeSos = sosAlerts.find((a) => a.isSelfCitizen && ['active', 'acknowledged'].includes(a.status));
  const unread = notifications.filter((n) => n.audience === 'citizen' && !n.read);
  const completedCount = history.filter((r) => r.status === 'completed').length;

  return (
    <div className="page-stack cit-home">
      <header className="cit-hero">
        <div className="cit-hero__copy">
          <p className="eyebrow">
            {greeting()}, {profile.name.split(' ')[0]}
          </p>
          <h1 className="cit-hero__title">
            What would make
            <br />
            <em>today lighter?</em>
          </h1>
          <p className="cit-hero__lede">
            Ask for a hand with something ordinary, or raise an SOS if you ever feel unsafe. Verified neighbours are
            close by.
          </p>

          <div className="cit-hero__actions">
            <Button size="lg" leftIcon={<Plus size={19} />} onClick={() => navigate('/citizen/requests/new')}>
              Request help
            </Button>
            <Button size="lg" variant="danger" leftIcon={<Siren size={18} />} onClick={() => navigate('/citizen/sos')}>
              Emergency SOS
            </Button>
          </div>

          <div className="cit-hero__meta">
            <span>
              <ShieldCheck size={15} /> Verified citizen · {profile.phone}
            </span>
            <span>
              <MapPin size={15} /> {profile.area}
            </span>
          </div>
        </div>

        <div className="cit-hero__visual">
          <div className="cit-hero__map">
            <AreaMap lat={28.5893} lng={77.2198} approximate />
            <div className="cit-hero__map-label">
              <span className="live-dot live-dot--emerald" />
              <span>
                <b>Your approximate area</b>
                <small>Volunteers see this until you confirm them</small>
              </span>
            </div>
          </div>
          <div className="cit-hero__float cit-hero__float--one">
            <span className="cit-hero__float-icon">
              <HeartHandshake size={17} />
            </span>
            <div>
              <b>2,148 neighbours</b>
              <small>helped each other this year</small>
            </div>
          </div>
          <div className="cit-hero__float cit-hero__float--two">
            <span className="cit-hero__float-icon cit-hero__float-icon--gold">
              <Clock size={17} />
            </span>
            <div>
              <b>Average reply · 6 min</b>
              <small>for requests nearby</small>
            </div>
          </div>
        </div>
      </header>

      {activeSos && (
        <Link to="/citizen/sos" className="sos-live-banner">
          <span className="sos-live-banner__icon">
            <Siren size={20} />
          </span>
          <div>
            <b>Your SOS is {activeSos.status === 'acknowledged' ? 'being answered' : 'live'}</b>
            <span>
              {activeSos.status === 'acknowledged' && activeSos.acknowledgedBy
                ? `${activeSos.recipients.find((r) => r.volunteerId === activeSos.acknowledgedBy)?.name ?? 'A volunteer'} is responding. `
                : 'Alerting adult volunteers nearby. '}
              Call 112 if you are in immediate danger.
            </span>
          </div>
          <span className="btn btn--danger btn--sm">
            <span className="btn__label">Open SOS</span>
            <span className="btn__icon btn__icon--right">
              <ArrowRight size={15} />
            </span>
          </span>
        </Link>
      )}

      {unread.length > 0 && (
        <Link to="/citizen/notifications" className="unread-strip">
          <span className="unread-strip__icon">
            <Bell size={17} />
          </span>
          <span>
            <b>{unread[0].title}</b>
            <small>{unread[0].body}</small>
          </span>
          <ArrowRight size={16} />
        </Link>
      )}

      <div className="cit-grid">
        <div className="cit-grid__main">
          {active ? (
            <section>
              <div className="section-head">
                <div>
                  <p className="eyebrow">In motion</p>
                  <h2 className="section-title">Your active request</h2>
                </div>
                <span className="section-head__aside">Updated {timeAgo(active.timeline[active.timeline.length - 1]?.at ?? active.createdAt)}</span>
              </div>
              <ActiveRequestCard request={active} />
            </section>
          ) : (
            <section>
              <div className="section-head">
                <div>
                  <p className="eyebrow">Need a hand?</p>
                  <h2 className="section-title">Start with something small</h2>
                </div>
              </div>
              <div className="start-row">
                {[
                  { label: 'Groceries & errands', cat: 'grocery_household' as const, hint: 'Pickup, carry bags, queue' },
                  { label: 'Tech help', cat: 'digital_literacy' as const, hint: 'Video calls, phone setup' },
                  { label: 'Walk with me', cat: 'safe_accompaniment' as const, hint: 'To the market or clinic' },
                  { label: 'Small home fixes', cat: 'specialized_services' as const, hint: 'Bulb, hinge or heavy lifting' },
                ].map((c) => (
                  <Link key={c.cat} to="/citizen/requests/new" className="start-card">
                    <CategoryGlyph category={c.cat} size="md" />
                    <div>
                      <b>{c.label}</b>
                      <small>{c.hint}</small>
                    </div>
                    <ArrowUpRight size={16} className="start-card__arrow" />
                  </Link>
                ))}
              </div>
            </section>
          )}

          <section>
            <div className="section-head">
              <div>
                <p className="eyebrow">Your history</p>
                <h2 className="section-title">Help you’ve asked for</h2>
              </div>
              <span className="section-head__aside">{history.length} requests</span>
            </div>
            {history.length === 0 ? (
              <EmptyState
                icon={<HeartHandshake size={26} />}
                title="No requests yet"
                body="When you ask for help, your completed and cancelled requests will be listed here."
                action={
                  <Button leftIcon={<Plus size={16} />} onClick={() => navigate('/citizen/requests/new')}>
                    Request help
                  </Button>
                }
              />
            ) : (
              <ul className="history-list">
                {history.map((r) => {
                  const vol = r.volunteer;
                  const target =
                    r.status === 'completed'
                      ? `/citizen/requests/${r.id}/complete`
                      : r.status === 'cancelled'
                        ? `/citizen/requests/${r.id}/task`
                        : `/citizen/requests/${r.id}/offers`;
                  return (
                    <li key={r.id}>
                      <Link to={target} className="history-item">
                        <CategoryGlyph category={r.category} size="md" />
                        <div className="history-item__copy">
                          <b>{r.title}</b>
                          <small>
                            {formatDate(r.createdAt)} · {r.area}
                            {vol ? ` · ${vol.name.split(' ')[0]} ${vol.name.split(' ').slice(-1)[0][0]}.` : ''}
                          </small>
                        </div>
                        <div className="history-item__right">
                          <StatusBadge status={r.status} />
                          {typeof r.rating === 'number' ? (
                            <span className="history-item__rating">
                              {Array.from({ length: 5 }).map((_, i) => (
                                <Star key={i} size={12} fill={i < r.rating! ? 'currentColor' : 'none'} />
                              ))}
                            </span>
                          ) : typeof r.rating === 'number' && r.rating > 0 ? null : r.status === 'cancelled' ? null : (
                            <span className="history-item__points">+{r.pointsValue} pts to volunteer</span>
                          )}
                        </div>
                        <ArrowUpRight size={17} className="history-item__arrow" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>

        <aside className="cit-grid__side">
          <section className="card side-card">
            <div className="side-card__head">
              <h3 className="card__title">Your circle</h3>
              <Link to="/citizen/profile" className="text-link text-link--sm">
                Manage
              </Link>
            </div>
            <p className="card__sub">Trusted contacts are recorded with every SOS alert you raise. No SMS is sent automatically in this prototype.</p>
            <ul className="contact-mini-list">
              {contacts.slice(0, 3).map((c) => (
                <li key={c.id}>
                  <Avatar name={c.name} color="#7A6A54" size="sm" />
                  <div>
                    <b>{c.name}</b>
                    <small>
                      {c.relation} · {c.phone}
                    </small>
                  </div>
                  <PhoneCall size={15} className="contact-mini-list__icon" />
                </li>
              ))}
            </ul>
            <Link to="/citizen/profile" className="btn btn--secondary btn--sm btn--block">
              <span className="btn__label">Add trusted contact</span>
            </Link>
          </section>

          <section className="card side-card side-card--sos">
            <div className="side-card__sos-head">
              <span className="side-card__sos-icon">
                <Siren size={19} />
              </span>
              <h3 className="card__title">In an emergency, start with 112</h3>
            </div>
            <p>
              HelpX can’t send an ambulance or the police. If you are in immediate danger or something is a medical
              emergency, call 112 first. You can also alert nearby volunteers at the same time.
            </p>
            <div className="side-card__sos-actions">
              <a href="tel:112" className="btn btn--danger btn--md btn--block">
                <span className="btn__icon">
                  <PhoneCall size={17} />
                </span>
                <span className="btn__label">Call 112</span>
              </a>
              <Button variant="danger-soft" block leftIcon={<Siren size={16} />} onClick={() => navigate('/citizen/sos')}>
                Open SOS
              </Button>
            </div>
          </section>

          <section className="card side-card side-card--stats">
            <div className="stat-mini">
              <b>{completedCount}</b>
              <span>tasks completed</span>
            </div>
            <div className="stat-mini">
              <b>{history.length}</b>
              <span>total requests</span>
            </div>
            <div className="stat-mini">
              <b>{contacts.length}</b>
              <span>trusted contacts</span>
            </div>
          </section>

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <Sparkles size={17} />
            </span>
            <div>
              <b>Not sure what to ask for?</b>
              <p>Describe it in your own words. HelpX suggests the category and priority — you stay in control.</p>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
