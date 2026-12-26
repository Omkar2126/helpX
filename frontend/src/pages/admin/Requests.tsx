import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  Eye,
  FileText,
  Filter,
  Info,
  Lock,
  MapPin,
  Search,
  ShieldCheck,
  Star,
  UserRound,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { CATEGORIES, getCategory } from '../../data/catalog';
import { Button, EmptyState, Input, Modal, Select } from '../../components/ui';
import { CategoryGlyph, PriorityBadge, StatusBadge } from '../../components/glyphs';
import { AdminHead, AdminStat } from './parts';
import { cn, formatDate, formatTime, pluralize, timeAgo } from '../../lib/utils';
import type { HelpRequest, RequestStatus } from '../../types';

const STATUS_OPTIONS: Array<{ value: RequestStatus | 'all'; label: string }> = [
  { value: 'all', label: 'Any status' },
  { value: 'open', label: 'Finding volunteers' },
  { value: 'offers', label: 'Volunteers interested' },
  { value: 'assigned', label: 'Volunteer confirmed' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'awaiting_confirmation', label: 'Awaiting confirmation' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
  { value: 'disputed', label: 'In review' },
];

const SOURCE_LABEL: Record<HelpRequest['source'], string> = {
  citizen: 'Citizen app',
  feed: 'Neighbourhood feed',
  task: 'Task',
  admin: 'Admin',
};

function volunteerNameOf(id?: string): string {
  if (!id) return '—';
  if (id === 'v-self') return 'You';
  return 'A volunteer';
}

export function AdminRequests() {
  const requests = useAppStore((s) => s.requests);

  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<RequestStatus | 'all'>('all');
  const [category, setCategory] = useState<string>('all');
  const [priority, setPriority] = useState<string>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = useMemo(() => requests.find((r) => r.id === selectedId) ?? null, [requests, selectedId]);

  const counts = useMemo(() => {
    const by = (s: RequestStatus) => requests.filter((r) => r.status === s).length;
    return {
      total: requests.length,
      finding: by('open') + by('offers'),
      active: by('assigned') + by('in_progress') + by('awaiting_confirmation'),
      completed: by('completed'),
      cancelled: by('cancelled') + by('disputed'),
    };
  }, [requests]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return requests
      .filter((r) => {
        if (status !== 'all' && r.status !== status) return false;
        if (category !== 'all' && r.category !== category) return false;
        if (priority !== 'all' && r.priority !== priority) return false;
        if (q) {
          const hay = `${r.title} ${r.description} ${r.citizenName} ${r.area} ${r.exactAddress} ${r.volunteerId ? r.volunteerId.substring(0,8) : ''} ${getCategory(r.category).label}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .slice()
      .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());
  }, [requests, query, status, category, priority]);

  const activeFilters = (status !== 'all' ? 1 : 0) + (category !== 'all' ? 1 : 0) + (priority !== 'all' ? 1 : 0) + (query.trim() ? 1 : 0);

  const resetFilters = () => {
    setQuery('');
    setStatus('all');
    setCategory('all');
    setPriority('all');
  };

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Operations"
        title="Requests"
        lede="Every help request across the neighbourhood — feed posts, citizen app requests, and what happened after a volunteer was confirmed. Read-only: outcomes are changed through Reports & disputes, never silently."
        actions={
          <span className="pill pill--neutral pill--lg">
            <Lock size={14} /> Read-only view
          </span>
        }
      />

      <section className="admin-stats-grid admin-stats-grid--5" aria-label="Request counts">
        <AdminStat label="All requests" value={counts.total} hint="All time" icon={<FileText size={20} />} tone="ink" />
        <AdminStat
          label="Finding volunteers"
          value={counts.finding}
          hint="Open or collecting offers"
          icon={<Search size={20} />}
          tone="sky"
          onClick={() => setStatus('open')}
        />
        <AdminStat
          label="In motion"
          value={counts.active}
          hint="Confirmed, travelling or awaiting confirmation"
          icon={<Clock size={20} />}
          tone="emerald"
          onClick={() => setStatus('awaiting_confirmation')}
        />
        <AdminStat
          label="Completed"
          value={counts.completed}
          hint="Confirmed by the citizen"
          icon={<CheckCircle2 size={20} />}
          tone="gold"
          onClick={() => setStatus('completed')}
        />
        <AdminStat
          label="Cancelled / disputed"
          value={counts.cancelled}
          hint="Closed without completion"
          icon={<AlertTriangle size={20} />}
          tone="coral"
          onClick={() => setStatus('cancelled')}
        />
      </section>

      <section className="admin-card">
        <div className="request-toolbar">
          <div className="input-wrap request-toolbar__search">
            <Search size={16} className="input-wrap__icon" />
            <Input
              className="input--with-icon"
              placeholder="Search requests, citizens, areas, addresses…"
              aria-label="Search requests"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button type="button" className="feed-toolbar__clear" aria-label="Clear search" onClick={() => setQuery('')}>
                <X size={14} />
              </button>
            )}
          </div>
          <Select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value as RequestStatus | 'all')}>
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
          <Select aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="all">Any category</option>
            {CATEGORIES.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </Select>
          <Select aria-label="Filter by priority" value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="all">Any priority</option>
            <option value="high">High priority</option>
            <option value="medium">Medium priority</option>
            <option value="low">Low priority</option>
          </Select>
          {activeFilters > 0 && (
            <Button variant="ghost" size="sm" leftIcon={<Filter size={15} />} onClick={resetFilters}>
              Clear filters
            </Button>
          )}
        </div>

        <p className="admin-card__fine admin-card__fine--top">
          <Info size={14} /> Showing {filtered.length} of {pluralize(requests.length, 'request')}
          {activeFilters > 0 ? ` · ${activeFilters} filter${activeFilters === 1 ? '' : 's'} active` : ''}
        </p>

        {filtered.length === 0 ? (
          <EmptyState
            icon={<Search size={26} />}
            title="No requests match those filters"
            body="Try a different status, category or search term — or clear the filters to see everything."
            action={<Button variant="secondary" onClick={resetFilters}>Clear filters</Button>}
          />
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table admin-table--requests">
              <thead>
                <tr>
                  <th>Request</th>
                  <th>Citizen</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Volunteer</th>
                  <th>Proof</th>
                  <th>Posted</th>
                  <th aria-label="View" />
                </tr>
              </thead>
              <tbody>
                {filtered.map((r) => (
                  <tr key={r.id} className="is-clickable" onClick={() => setSelectedId(r.id)}>
                    <td>
                      <div className="req-cell">
                        <CategoryGlyph category={r.category} size="sm" />
                        <span>
                          <b className="admin-table__title">{r.title}</b>
                          <span className="admin-table__sub">
                            {getCategory(r.category).label} · {r.area} · {SOURCE_LABEL[r.source]}
                          </span>
                        </span>
                      </div>
                    </td>
                    <td>
                      <b className="admin-table__plain">{r.citizenName}</b>
                      <span className="admin-table__sub">{r.citizenShort}</span>
                    </td>
                    <td>
                      <PriorityBadge priority={r.priority} withDot={false} />
                    </td>
                    <td>
                      <StatusBadge status={r.status} />
                    </td>
                    <td>{r.volunteerId ? volunteerNameOf(r.volunteerId) : <span className="admin-table__muted">Not assigned</span>}</td>
                    <td>
                      {r.photoProofConsent ? (
                        <span className={cn('pill', r.proofs.length > 0 ? 'pill--emerald' : 'pill--neutral')}>
                          <Camera size={12} /> {r.proofs.length > 0 ? `${r.proofs.length} photo${r.proofs.length === 1 ? '' : 's'}` : 'Consented'}
                        </span>
                      ) : (
                        <span className="pill pill--neutral">
                          <FileText size={12} /> Note only
                        </span>
                      )}
                    </td>
                    <td className="is-nowrap">{timeAgo(r.createdAt)}</td>
                    <td>
                      <span className="admin-table__eye" aria-hidden>
                        <Eye size={16} />
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Request detail modal */}
      <Modal
        open={Boolean(selected)}
        onClose={() => setSelectedId(null)}
        size="lg"
        eyebrow={selected ? `Request ${selected.id}` : undefined}
        title={selected?.title}
        footer={
          selected && (
            <>
              <span className="modal-foot-note">
                <Lock size={13} /> Admin view · citizens and volunteers never see this combined record
              </span>
              <Button variant="secondary" onClick={() => setSelectedId(null)}>
                Close
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="req-detail">
            <div className="req-detail__badges">
              <StatusBadge status={selected.status} />
              <PriorityBadge priority={selected.priority} />
              <span className="pill pill--neutral">{getCategory(selected.category).label}</span>
              <span className="pill pill--neutral">{SOURCE_LABEL[selected.source]}</span>
            </div>

            <p className="req-detail__desc">{selected.description}</p>

            <div className="req-detail__grid">
              <div className="req-detail__block">
                <span className="field__label">
                  <UserRound size={14} /> Citizen
                </span>
                <b>{selected.citizenName}</b>
                <small>
                  {selected.citizenPhone ?? 'No phone on record'} · {selected.area}
                </small>
                <small>
                  <MapPin size={12} /> {selected.exactAddress}
                </small>
              </div>
              <div className="req-detail__block">
                <span className="field__label">
                  <ShieldCheck size={14} /> Volunteer
                </span>
                <b>{selected.volunteerId ? volunteerNameOf(selected.volunteerId) : 'Not yet confirmed'}</b>
                <small>
                  {selected.volunteerId
                    ? 'Exact address and phone were shared with this volunteer only.'
                    : 'Address and phone stay hidden from every volunteer until the citizen confirms one.'}
                </small>
              </div>
              <div className="req-detail__block">
                <span className="field__label">
                  <Clock size={14} /> Timing
                </span>
                <b>{selected.scheduledFor ? `${formatDate(selected.scheduledFor)} · ${formatTime(selected.scheduledFor)}` : 'Flexible / as soon as possible'}</b>
                <small>
                  Posted {formatDate(selected.createdAt)} at {formatTime(selected.createdAt)} ({timeAgo(selected.createdAt)})
                </small>
                {selected.completedAt && (
                  <small>
                    Completed {formatDate(selected.completedAt)} at {formatTime(selected.completedAt)}
                  </small>
                )}
              </div>
              <div className="req-detail__block">
                <span className="field__label">
                  <Star size={14} /> Points & proof
                </span>
                <b>
                  {selected.basePointsAwarded ?? selected.pointsValue} base
                  {selected.bonusAwarded ? ` + ${selected.bonusAwarded} bonus` : ''} pts
                </b>
                <small>
                  {selected.photoProofConsent
                    ? 'Citizen consented to completion photo proof (faces never required).'
                    : 'Citizen opted out of photos — written completion note only.'}
                </small>
              </div>
            </div>

            {selected.status === 'cancelled' && selected.cancelledReason && (
              <div className="req-detail__note req-detail__note--warning">
                <AlertTriangle size={16} />
                <div>
                  <b>Cancelled</b>
                  <p>{selected.cancelledReason}</p>
                </div>
              </div>
            )}

            {selected.safetyFlag && (
              <div className="req-detail__note req-detail__note--danger">
                <AlertTriangle size={16} />
                <div>
                  <b>Safety concern flagged by the citizen</b>
                  <p>
                    Points bonus was skipped for this task. See Reports &amp; disputes for the full report
                    {selected.feedback ? ` — “${selected.feedback}”` : '.'}
                  </p>
                </div>
              </div>
            )}

            {(selected.rating || selected.feedback) && (
              <div className="req-detail__feedback">
                <span className="field__label">
                  <Star size={14} /> Citizen feedback
                </span>
                {selected.rating ? (
                  <span className="pill pill--gold">
                    <Star size={13} fill="currentColor" /> {selected.rating}.0 out of 5
                  </span>
                ) : null}
                {selected.feedback && <blockquote>“{selected.feedback}”</blockquote>}
              </div>
            )}

            {selected.photoProofConsent && selected.proofs.length > 0 && (
              <div className="req-detail__proofs">
                <span className="field__label">
                  <Camera size={14} /> Completion photos · {selected.proofs.length}
                </span>
                <div className="req-detail__proof-grid">
                  {selected.proofs.map((p) => (
                    <figure key={p.id} className="req-detail__proof">
                      {p.url ? <img src={p.url} alt={`Completion proof: ${p.fileName}`} /> : <FileText size={22} />}
                      <figcaption>
                        {p.fileName}
                      </figcaption>
                    </figure>
                  ))}
                </div>
                <p className="req-detail__fine">
                  <Info size={13} /> Visible to the citizen, the assigned volunteer and admins only.
                </p>
              </div>
            )}

            {!selected.photoProofConsent && selected.completionNote && (
              <div className="req-detail__note req-detail__note--neutral">
                <FileText size={16} />
                <div>
                  <b>Completion note</b>
                  <p>“{selected.completionNote}”</p>
                </div>
              </div>
            )}

            {selected.ai && (
              <div className="req-detail__ai">
                <span className="field__label">AI review at posting</span>
                <p>
                  Suggested {getCategory(selected.ai.category).label} · {selected.ai.priority} priority ·{' '}
                  {Math.round(selected.ai.confidence * 100)}% confidence
                  {selected.ai.professionalAssistance ? ' · professional assistance recommended' : ''}
                </p>
                {selected.ai.safetyNote && <small>{selected.ai.safetyNote}</small>}
              </div>
            )}

            <div className="req-detail__timeline">
              <span className="field__label">
                <Clock size={14} /> Timeline
              </span>
              <ol className="activity-log">
                {selected.timeline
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
                            ? 'Citizen'
                            : e.actor === 'volunteer'
                              ? 'Volunteer'
                              : e.actor === 'admin'
                                ? 'HelpX admin'
                                : 'HelpX'}
                        </small>
                      </div>
                    </li>
                  ))}
              </ol>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
