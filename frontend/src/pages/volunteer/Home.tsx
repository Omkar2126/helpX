import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Award,
  BadgeCheck,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  Clock,
  Filter,
  HeartHandshake,
  ListFilter,
  MapPin,
  Power,
  Search,
  ShieldCheck,
  Siren,
  SlidersHorizontal,
  Sparkles,
  Star,
  Target,
  TrendingUp,
  Users,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { PRIORITY_ORDER, getCategory } from '../../data/catalog';
import { Button, EmptyState, InlineNotice, Input, Modal, Select } from '../../components/ui';
import { RequestCard } from '../../components/RequestCard';
import { CategoryGlyph, StatusBadge } from '../../components/glyphs';
import { AreaMap } from '../../components/MapPicker';
import { cn, formatElapsed, pluralize, timeAgo } from '../../lib/utils';
import type { CategoryId, Priority } from '../../types';

type SortKey = 'recommended' | 'nearest' | 'newest' | 'points';
type PriorityFilter = 'all' | Priority;

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

export function VolunteerHome() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const volunteer = useAppStore((s) => s.volunteer);
  const requests = useAppStore((s) => s.requests);
  const offers = useAppStore((s) => s.offers);
  const sosAlerts = useAppStore((s) => s.sosAlerts);
  const settings = useAppStore((s) => s.settings);
  const rewards = useAppStore((s) => s.rewards);
  const toggleAvailability = useAppStore((s) => s.toggleAvailability);
  const acknowledgeSos = useAppStore((s) => s.acknowledgeSos);

  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<CategoryId | 'all'>('all');
  const [priority, setPriority] = useState<PriorityFilter>('all');
  const [sort, setSort] = useState<SortKey>('recommended');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [sosOpen, setSosOpen] = useState(false);
  const [now] = useState(Date.now());

  const p = volunteer.profile;
  const isStudent = p.accountType === 'student';
  const available = p.available;

  const feed = useMemo(
    () =>
      requests.filter((r) => {
        if (r.citizenId === 'c-self') return false;
        return r.status === 'open' || r.status === 'offers';
      }),
    [requests],
  );

  const myActiveTask = useMemo(
    () =>
      requests.find(
        (r) => r.volunteerId === 'v-self' && ['assigned', 'in_progress', 'awaiting_confirmation'].includes(r.status),
      ),
    [requests],
  );

  // Students never receive SOS alerts; they only see everyday nearby requests.
  const activeSos = useMemo(
    () =>
      p.accountType === 'student'
        ? undefined
        : sosAlerts.find(
            (a) =>
              a.status === 'alerting' &&
              !a.isSelfCitizen &&
              a.recipients.some((r) => r.volunteerId === 'v-self' && r.status === 'sent'),
          ),
    [sosAlerts, p.accountType],
  );

  const categoriesInFeed = useMemo(() => {
    const set = new Set<CategoryId>();
    feed.forEach((r) => set.add(r.category));
    return Array.from(set);
  }, [feed]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = feed.filter((r) => {
      if (category !== 'all' && r.category !== category) return false;
      if (priority !== 'all' && r.priority !== priority) return false;
      if (q) {
        const hay = `${r.title} ${r.description} ${r.area} ${getCategory(r.category).label}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const sorted = list.slice().sort((a, b) => {
      if (sort === 'nearest') return (a.distanceKm ?? 99) - (b.distanceKm ?? 99);
      if (sort === 'newest') return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
      if (sort === 'points') return b.pointsValue - a.pointsValue;
      const score = (r: (typeof list)[number]) => {
        const pr = PRIORITY_ORDER[r.priority] * 10 + Math.max(0, 8 - (r.distanceKm ?? 5)) + (r.priority === 'high' ? 6 : 0);
        return pr;
      };
      return score(b) - score(a);
    });
    return sorted;
  }, [feed, query, category, priority, sort]);

  const activeFilterCount = (category !== 'all' ? 1 : 0) + (priority !== 'all' ? 1 : 0);
  const selfOfferFor = (requestId: string) => offers.find((o) => o.requestId === requestId && o.volunteerId === 'v-self' && o.status === 'pending');

  const badgeCount = volunteer.badges.filter((b) => b.earned).length;
  const nextCert = rewards.find((c) => p.tasksCompleted < c.minTasks || p.points < c.pointsCost);
  const eligibleCerts = rewards.filter((c) => p.tasksCompleted >= c.minTasks && p.points >= c.pointsCost).length;

  const mapMarkers = filtered.map((r) => ({
    lat: r.lat,
    lng: r.lng,
    tone: r.priority === 'high' ? ('coral' as const) : r.priority === 'medium' ? ('gold' as const) : ('emerald' as const),
  }));

  return (
    <div className="page-stack vol-home">
      {/* ── Hero / availability ── */}
      <header className="vol-hero">
        <div className="vol-hero__copy">
          <p className="eyebrow">
            {greeting()}, {p.name.split(' ')[0]}
          </p>
          <h1 className="vol-hero__title">
            {available ? (
              <>
                You’re available.
                <br />
                <em>{feed.length} neighbours could use a hand.</em>
              </>
            ) : (
              <>
                You’re off duty.
                <br />
                <em>Rest is part of giving well.</em>
              </>
            )}
          </h1>
          <p className="vol-hero__lede">
            {isStudent
              ? 'As a student volunteer you’ll see everyday requests nearby. SOS alerts are reserved for verified adult volunteers.'
              : available
                ? `New requests within ${p.serviceRadiusKm} km will pop up here, and you’ll get SOS alerts within ${settings.sosRadiusKm} km.`
                : `Turn availability on whenever you have a little time. Your service radius is ${p.serviceRadiusKm} km.`}
          </p>
          <div className="vol-hero__badges">
            <span className="pill pill--emerald">
              <BadgeCheck size={14} /> {p.volunteerCode}
            </span>
            <span className="pill pill--gold">
              <Star size={13} fill="currentColor" /> {p.rating} rating
            </span>
            <span className="pill pill--neutral">
              {isStudent ? 'Student volunteer' : 'Adult volunteer'} · {p.area.split(',')[0]}
            </span>
          </div>
        </div>

        <div className="avail-card">
          <div className="avail-card__top">
            <span className={cn('avail-card__icon', available && 'is-on')}>
              <Power size={22} />
            </span>
            <div>
              <span className="avail-card__label">Availability</span>
              <b className={cn(available ? 'is-on' : 'is-off')}>{available ? 'Available for requests' : 'Not accepting requests'}</b>
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={available}
            aria-label="Toggle availability"
            className={cn('avail-switch', available && 'is-on')}
            onClick={() => {
              toggleAvailability();
              pushToast(available ? 'You’re off duty. You won’t receive new-match alerts.' : 'You’re available. Nearby requests will pop up as they arrive.', 'info');
            }}
          >
            <span className="avail-switch__knob" />
            <span className="avail-switch__text">{available ? 'ON' : 'OFF'}</span>
          </button>
          <ul className="avail-card__list">
            <li>
              <CheckCircle2 size={15} /> New matches within {p.serviceRadiusKm} km
            </li>
            <li>
              {isStudent ? <X size={15} /> : <CheckCircle2 size={15} />} SOS alerts nearby {isStudent ? '(adults only)' : `within ${settings.sosRadiusKm} km`}
            </li>
            <li>
              <CheckCircle2 size={15} /> You choose what to accept — always
            </li>
          </ul>
          <Link to="/volunteer/profile" className="avail-card__link">
            Change service radius <ChevronRight size={14} />
          </Link>
        </div>
      </header>

      {/* ── Active task strip ── */}
      {myActiveTask && (
        <Link to={`/volunteer/tasks/${myActiveTask.id}`} className="vol-task-strip">
          <span className="vol-task-strip__icon">
            <HeartHandshake size={22} />
          </span>
          <div className="vol-task-strip__copy">
            <span className="vol-task-strip__kicker">
              <span className="live-dot live-dot--emerald" /> You have a task in motion
            </span>
            <b>{myActiveTask.title}</b>
            <small>
              {myActiveTask.citizenShort} · {myActiveTask.area} · {myActiveTask.status === 'awaiting_confirmation' ? 'Waiting for citizen confirmation' : myActiveTask.status === 'in_progress' ? 'In progress' : 'Confirmed — ready to start'}
            </small>
          </div>
          <StatusBadge status={myActiveTask.status} />
          <span className="btn btn--primary btn--md">
            <span className="btn__label">{myActiveTask.status === 'assigned' ? 'Start task' : 'Open task'}</span>
            <span className="btn__icon btn__icon--right">
              <ArrowRight size={16} />
            </span>
          </span>
        </Link>
      )}

      {/* ── SOS banner ── */}
      {activeSos && (
        <button type="button" className="sos-banner" onClick={() => setSosOpen(true)}>
          <span className="sos-banner__pulse" aria-hidden />
          <span className="sos-banner__copy">
            <span className="sos-banner__eyebrow">
              <Siren size={15} /> SOS nearby · {formatElapsed(Math.max(0, Math.floor((now - new Date(activeSos.createdAt).getTime()) / 1000)))} ago
            </span>
            <span className="sos-banner__title">
              {activeSos.citizenName.split(' ')[0]} in {activeSos.area} has raised an SOS
            </span>
            <span className="sos-banner__sub">
              {activeSos.recipients.find((r) => r.volunteerId === 'v-self')?.distanceKm} km away · Approximate area shown · Tap to see if you can respond
            </span>
          </span>
          <span className="sos-banner__cta">Respond</span>
        </button>
      )}

      {/* ── Impact strip ── */}
      <section className="vol-stats">
        <div className="vol-stat">
          <span className="vol-stat__icon vol-stat__icon--emerald">
            <Award size={20} />
          </span>
          <div>
            <b>{p.points}</b>
            <span>points available</span>
          </div>
          <Link to="/volunteer/points" className="vol-stat__link">
            Redeem <ChevronRight size={13} />
          </Link>
        </div>
        <div className="vol-stat">
          <span className="vol-stat__icon vol-stat__icon--gold">
            <HeartHandshake size={20} />
          </span>
          <div>
            <b>{p.tasksCompleted}</b>
            <span>tasks completed</span>
          </div>
          <span className="vol-stat__note">{badgeCount} badges earned</span>
        </div>
        <div className="vol-stat">
          <span className="vol-stat__icon vol-stat__icon--violet">
            <TrendingUp size={20} />
          </span>
          <div>
            <b>{p.lifetimeEarned}</b>
            <span>points earned overall</span>
          </div>
          <span className="vol-stat__note">{eligibleCerts} certificate{eligibleCerts === 1 ? '' : 's'} ready</span>
        </div>
        <div className="vol-stat">
          <span className="vol-stat__icon vol-stat__icon--sky">
            <Target size={20} />
          </span>
          <div>
            <b>{nextCert ? `${nextCert.pointsCost - p.points}` : 'All'}</b>
            <span>{nextCert ? `points to ${nextCert.title.replace('Certificate of ', '')}` : 'certificates unlocked'}</span>
          </div>
          <Link to="/volunteer/points" className="vol-stat__link">
            Certificates <ChevronRight size={13} />
          </Link>
        </div>
      </section>

      {!available && (
        <InlineNotice tone="warning" icon={<Clock size={18} />} title="You’re not receiving alerts right now">
          You can still browse. Turn availability on to receive new-match pop-ups and SOS alerts while you use the app.
        </InlineNotice>
      )}

      {/* ── Feed + side ── */}
      <div className="vol-feed-grid">
        <div className="vol-feed-main">
          <div className="section-head">
            <div>
              <p className="eyebrow">Nearby requests</p>
              <h2 className="section-title">Choose where you can help</h2>
            </div>
            <span className="section-head__aside">
              {pluralize(filtered.length, 'request')} within {p.serviceRadiusKm} km
            </span>
          </div>

          {/* filter bar */}
          <div className="feed-toolbar">
            <div className="input-wrap feed-toolbar__search">
              <Search size={16} className="input-wrap__icon" />
              <Input
                className="input--with-icon"
                placeholder="Search requests, areas or skills…"
                value={query}
                aria-label="Search requests"
                onChange={(e) => setQuery(e.target.value)}
              />
              {query && (
                <button type="button" className="feed-toolbar__clear" aria-label="Clear search" onClick={() => setQuery('')}>
                  <X size={14} />
                </button>
              )}
            </div>
            <div className="feed-toolbar__controls">
              <Select
                aria-label="Sort requests"
                value={sort}
                onChange={(e) => setSort(e.target.value as SortKey)}
                className="feed-toolbar__select"
              >
                <option value="recommended">Recommended</option>
                <option value="nearest">Nearest first</option>
                <option value="newest">Newest first</option>
                <option value="points">Most points</option>
              </Select>
              <Button
                variant="secondary"
                leftIcon={<SlidersHorizontal size={16} />}
                onClick={() => setFiltersOpen((v) => !v)}
                className={cn(filtersOpen && 'is-active')}
              >
                Filters{activeFilterCount > 0 ? ` · ${activeFilterCount}` : ''}
              </Button>
            </div>
          </div>

          {/* category chips */}
          <div className="filter-chips" role="tablist" aria-label="Filter by category">
            <button
              type="button"
              role="tab"
              aria-selected={category === 'all'}
              className={cn('filter-chip', category === 'all' && 'is-active')}
              onClick={() => setCategory('all')}
            >
              All requests <span>{feed.length}</span>
            </button>
            {categoriesInFeed.map((c) => (
              <button
                key={c}
                type="button"
                role="tab"
                aria-selected={category === c}
                className={cn('filter-chip', category === c && 'is-active')}
                onClick={() => setCategory(category === c ? 'all' : c)}
              >
                {getCategory(c).label} <span>{feed.filter((r) => r.category === c).length}</span>
              </button>
            ))}
          </div>

          {filtersOpen && (
            <div className="filter-panel">
              <div className="filter-panel__group">
                <span className="field__label">Priority</span>
                <div className="filter-pills" role="radiogroup" aria-label="Priority filter">
                  {(['all', 'high', 'medium', 'low'] as const).map((pr) => (
                    <button
                      key={pr}
                      type="button"
                      role="radio"
                      aria-checked={priority === pr}
                      className={cn('filter-pill', priority === pr && 'is-active', pr !== 'all' && `filter-pill--${pr}`)}
                      onClick={() => setPriority(pr)}
                    >
                      {pr === 'all' ? 'Any priority' : pr === 'high' ? 'High' : pr === 'medium' ? 'Medium' : 'Low'}
                    </button>
                  ))}
                </div>
              </div>
              <div className="filter-panel__group">
                <span className="field__label">Quick filters</span>
                <div className="filter-pills">
                  <button
                    type="button"
                    className={cn('filter-pill', sort === 'nearest' && 'is-active')}
                    onClick={() => setSort(sort === 'nearest' ? 'recommended' : 'nearest')}
                  >
                    <MapPin size={13} /> Within 1 km
                  </button>
                  <button
                    type="button"
                    className={cn('filter-pill', priority === 'low' && 'is-active')}
                    onClick={() => setPriority(priority === 'low' ? 'all' : 'low')}
                  >
                    <Clock size={13} /> Low priority · can wait
                  </button>
                  <button
                    type="button"
                    className={cn('filter-pill', priority === 'high' && 'is-active')}
                    onClick={() => setPriority(priority === 'high' ? 'all' : 'high')}
                  >
                    <Sparkles size={13} /> Urgent first
                  </button>
                </div>
              </div>
              {activeFilterCount > 0 && (
                <button
                  type="button"
                  className="text-link text-link--sm filter-panel__reset"
                  onClick={() => {
                    setCategory('all');
                    setPriority('all');
                    setQuery('');
                  }}
                >
                  Reset filters
                </button>
              )}
            </div>
          )}

          {filtered.length === 0 ? (
            <EmptyState
              icon={feed.length === 0 ? <CheckCircle2 size={26} /> : <Filter size={26} />}
              title={feed.length === 0 ? 'You’re all caught up' : 'No requests match those filters'}
              body={
                feed.length === 0
                  ? 'There are no open requests nearby right now. New ones will pop up here when available.'
                  : 'Try clearing your search or widening the filters.'
              }
              action={
                (query || activeFilterCount > 0) && (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setQuery('');
                      setCategory('all');
                      setPriority('all');
                    }}
                  >
                    Clear everything
                  </Button>
                )
              }
            />
          ) : (
            <div className="feed-cards">
              {filtered.map((r) => {
                const offered = selfOfferFor(r.id);
                return (
                  <div key={r.id} className="feed-item">
                    <RequestCard request={r} onOpen={() => navigate(`/volunteer/requests/${r.id}`)} />
                    {offered && (
                      <span className="feed-item__flag">
                        <CheckCircle2 size={14} /> Interest sent · waiting for {r.citizenShort.split(' ')[0]} to confirm
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <aside className="vol-feed-side">
          <section className="card side-card vol-map-card">
            <div className="side-card__head">
              <h3 className="card__title">Requests around you</h3>
              <span className="pill pill--emerald">
                <MapPin size={13} /> {p.area.split(',')[0]}
              </span>
            </div>
            <div className="vol-map-card__map">
              <AreaMap
                lat={28.5893}
                lng={77.2198}
                markers={mapMarkers}
                showLabels={false}
              />
            </div>
            <div className="vol-map-card__legend">
              <span>
                <i className="legend-dot legend-dot--coral" /> High
              </span>
              <span>
                <i className="legend-dot legend-dot--gold" /> Medium
              </span>
              <span>
                <i className="legend-dot legend-dot--emerald" /> Low
              </span>
            </div>
            <p className="side-card__fine">
              <ShieldCheck size={13} /> Pins show approximate neighbourhoods only. Exact addresses are shared after a
              citizen confirms you.
            </p>
          </section>

          <section className="card side-card">
            <div className="side-card__head">
              <h3 className="card__title">Your next certificate</h3>
              <Link to="/volunteer/points" className="text-link text-link--sm">
                View all
              </Link>
            </div>
            {nextCert ? (
              <>
                <div className="cert-progress">
                  <div className="cert-progress__head">
                    <b>{nextCert.title}</b>
                    <span className="pill pill--neutral">{nextCert.pointsCost} pts</span>
                  </div>
                  <div className="progress-bar">
                    <span style={{ width: `${Math.min(100, (p.points / nextCert.pointsCost) * 100)}%` }} />
                  </div>
                  <div className="cert-progress__meta">
                    <span>
                      {p.points} / {nextCert.pointsCost} points
                    </span>
                    <span>
                      {p.tasksCompleted} / {nextCert.minTasks} tasks
                    </span>
                  </div>
                </div>
                <p className="card__sub">
                  {p.tasksCompleted < nextCert.minTasks
                    ? `Complete ${nextCert.minTasks - p.tasksCompleted} more task${nextCert.minTasks - p.tasksCompleted === 1 ? '' : 's'} and earn ${Math.max(0, nextCert.pointsCost - p.points)} more points to unlock it.`
                    : `You’ve met both requirements — redeem it any time from Points & certificates.`}
                </p>
                <Link to="/volunteer/points" className="btn btn--secondary btn--sm btn--block">
                  <span className="btn__label">Go to points &amp; certificates</span>
                </Link>
              </>
            ) : (
              <InlineNotice tone="success" icon={<Award size={17} />}>
                Every certificate tier is unlocked. Redeem one from Points &amp; certificates.
              </InlineNotice>
            )}
          </section>

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <CalendarClock size={17} />
            </span>
            <div>
              <b>How confirmations work</b>
              <p>
                You express interest, then the citizen chooses. It’s not first-come-first-served — a clear short note
                about why you can help makes a real difference.
              </p>
            </div>
          </section>

          <section className="card side-card">
            <h3 className="card__title">Recent activity</h3>
            <ul className="mini-ledger">
              {volunteer.ledger.slice(0, 4).map((l) => (
                <li key={l.id}>
                  <span className={cn('mini-ledger__icon', l.points < 0 && 'is-negative')}>
                    {l.points < 0 ? <Award size={15} /> : <HeartHandshake size={15} />}
                  </span>
                  <div>
                    <b>{l.title}</b>
                    <small>{timeAgo(l.at)}</small>
                  </div>
                  <span className={cn('mini-ledger__pts', l.points < 0 && 'is-negative')}>
                    {l.points > 0 ? '+' : ''}
                    {l.points}
                  </span>
                </li>
              ))}
            </ul>
            <Link to="/volunteer/points" className="text-link text-link--sm">
              See full ledger <ChevronRight size={13} />
            </Link>
          </section>
        </aside>
      </div>

      {/* SOS respond modal */}
      <Modal
        open={sosOpen && Boolean(activeSos)}
        onClose={() => setSosOpen(false)}
        size="md"
        className="alert-modal alert-modal--sos"
        eyebrow={
          <span className="alert-eyebrow alert-eyebrow--sos">
            <span className="live-dot live-dot--coral" /> SOS nearby
          </span>
        }
        title={activeSos ? `${activeSos.citizenName.split(' ')[0]} needs help in ${activeSos.area}` : ''}
      >
        {activeSos && (
          <div className="sos-pop">
            <div className="sos-pop__hero">
              <span className="sos-glyph sos-glyph--lg">
                <Siren size={24} />
              </span>
              <div>
                <p className="sos-pop__kind">{activeSos.category === 'personal_safety' ? 'Feeling unsafe' : activeSos.category} emergency</p>
                <p className="sos-pop__where">
                  <MapPin size={14} /> {activeSos.area}, approx. {activeSos.recipients.find((r) => r.volunteerId === 'v-self')?.distanceKm} km away
                </p>
              </div>
            </div>
            <p className="sos-pop__lead">
              Before you acknowledge, you can only see {activeSos.citizenName.split(' ')[0]}’s approximate area — not the
              exact address or phone number. If you can head there or stay on the phone now, let them know.
            </p>
            <ul className="sos-pop__facts">
              <li>
                <ShieldCheck size={16} /> They have been advised to call <b>112</b> if they are in immediate danger.
              </li>
              <li>
                <Clock size={16} /> Only acknowledge if you can respond now. Exact details unlock for you only.
              </li>
              <li>
                <Users size={16} /> {activeSos.recipients.filter((r) => r.status === 'sent').length} adult volunteers were alerted around the same time.
              </li>
            </ul>
            <div className="sos-pop__actions">
              <Button variant="ghost" onClick={() => setSosOpen(false)}>
                Not now
              </Button>
              <Button
                variant="danger"
                size="lg"
                leftIcon={<Siren size={18} />}
                onClick={() => {
                  if (isStudent || !available) {
                    pushToast(
                      isStudent
                        ? 'Student volunteers don’t receive SOS alerts.'
                        : 'Go available first to respond to SOS alerts.',
                      'error',
                    );
                    return;
                  }
                  acknowledgeSos(activeSos.id, 'v-self');
                  setSosOpen(false);
                  pushToast(
                    `You acknowledged the SOS. ${activeSos.citizenName.split(' ')[0]} can see you’re responding.`,
                    'success',
                  );
                  navigate('/volunteer/tasks');
                }}
              >
                I can respond
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
