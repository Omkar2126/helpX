import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  Award,
  Ban,
  CheckCircle2,
  Info,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  UserRound,
  Users as UsersIcon,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Avatar, Button, EmptyState, Field, InlineNotice, Input, Modal, Select, Textarea } from '../../components/ui';
import { AdminHead, AdminStat } from './parts';
import { cn, formatDate, formatNumber, formatTime, timeAgo } from '../../lib/utils';
import type { AdminUser } from '../../types';

const ROLE_META: Record<AdminUser['role'], { label: string; pill: string }> = {
  citizen: { label: 'Citizen', pill: 'pill--sky' },
  volunteer: { label: 'Volunteer', pill: 'pill--emerald' },
  admin: { label: 'Admin', pill: 'pill--gold' },
  institution_reviewer: { label: 'Reviewer', pill: 'pill--violet' },
};

const STATUS_META: Record<AdminUser['status'], { label: string; pill: string }> = {
  active: { label: 'Active', pill: 'pill--emerald' },
  suspended: { label: 'Suspended', pill: 'pill--coral' },
  pending_deletion: { label: 'Deletion requested', pill: 'pill--amber' },
  deleted: { label: 'Deleted', pill: 'pill--neutral' },
};

const SUSPEND_DURATIONS = [
  { value: '0', label: 'Until manually restored' },
  { value: '24', label: '24 hours' },
  { value: '72', label: '3 days' },
  { value: '168', label: '7 days' },
];

type StatusFilter = 'all' | AdminUser['status'];
type RoleFilter = 'all' | AdminUser['role'];

export function AdminUsers() {
  const pushToast = useToastStore((s) => s.push);
  const adminUsers = useAppStore((s) => s.adminUsers);
  const suspendUser = useAppStore((s) => s.adminSuspendUser);
  const restoreUser = useAppStore((s) => s.adminRestoreUser);
  const adjustPoints = useAppStore((s) => s.adminAdjustPoints);

  const [params, setParams] = useSearchParams();
  const initialStatus = (params.get('filter') as StatusFilter | null) ?? 'all';
  const [status, setStatus] = useState<StatusFilter>(
    ['all', 'active', 'suspended', 'pending_deletion', 'deleted'].includes(initialStatus) ? initialStatus : 'all',
  );
  const [role, setRole] = useState<RoleFilter>('all');
  const [query, setQuery] = useState('');

  const [suspendTarget, setSuspendTarget] = useState<AdminUser | null>(null);
  const [suspendReason, setSuspendReason] = useState('');
  const [suspendHours, setSuspendHours] = useState('0');
  const [suspendError, setSuspendError] = useState<string | null>(null);

  const [restoreTarget, setRestoreTarget] = useState<AdminUser | null>(null);
  const [restoreReason, setRestoreReason] = useState('');
  const [restoreError, setRestoreError] = useState<string | null>(null);

  const [pointsTarget, setPointsTarget] = useState<AdminUser | null>(null);
  const [pointsDelta, setPointsDelta] = useState('');
  const [pointsReason, setPointsReason] = useState('');
  const [pointsError, setPointsError] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);

  const counts = useMemo(
    () => ({
      total: adminUsers.length,
      citizens: adminUsers.filter((u) => u.role === 'citizen').length,
      volunteers: adminUsers.filter((u) => u.role === 'volunteer').length,
      suspended: adminUsers.filter((u) => u.status === 'suspended').length,
      deletions: adminUsers.filter((u) => u.status === 'pending_deletion').length,
    }),
    [adminUsers],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return adminUsers
      .filter((u) => (status === 'all' ? true : u.status === status))
      .filter((u) => (role === 'all' ? true : u.role === role))
      .filter((u) => (q ? `${u.name} ${u.email} ${u.phone}`.toLowerCase().includes(q) : true))
      .slice()
      .sort((a, b) => {
        const rank = (u: AdminUser) => (u.status === 'suspended' ? 0 : u.status === 'pending_deletion' ? 1 : 2);
        if (rank(a) !== rank(b)) return rank(a) - rank(b);
        return a.name.localeCompare(b.name);
      });
  }, [adminUsers, status, role, query]);

  const clearFilters = () => {
    setQuery('');
    setStatus('all');
    setRole('all');
    if (params.has('filter')) {
      const next = new URLSearchParams(params);
      next.delete('filter');
      setParams(next, { replace: true });
    }
  };

  const filterActive = status !== 'all' || role !== 'all' || query.trim().length > 0;

  const openSuspend = (user: AdminUser) => {
    setSuspendTarget(user);
    setSuspendReason('');
    setSuspendHours('0');
    setSuspendError(null);
  };

  const submitSuspend = async () => {
    if (!suspendTarget || busy) return;
    const reason = suspendReason.trim();
    if (reason.length < 3) {
      setSuspendError('Add a short reason (at least 3 characters). It’s shown to the user.');
      return;
    }
    const hours = Number(suspendHours) > 0 ? Number(suspendHours) : undefined;
    const target = suspendTarget;
    setBusy(true);
    const res = await suspendUser(target.id, reason, hours);
    setBusy(false);
    if (!res.ok) {
      setSuspendError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast(
      `${target.name} suspended${hours ? ` for ${hours} hour${hours === 1 ? '' : 's'}` : ''}. Active sessions were revoked.`,
      'info',
    );
    setSuspendTarget(null);
  };

  const openRestore = (user: AdminUser) => {
    setRestoreTarget(user);
    setRestoreReason('');
    setRestoreError(null);
  };

  const submitRestore = async () => {
    if (!restoreTarget || busy) return;
    const reason = restoreReason.trim();
    if (reason.length < 3) {
      setRestoreError('Add a short reason for restoring the account (at least 3 characters).');
      return;
    }
    const target = restoreTarget;
    setBusy(true);
    const res = await restoreUser(target.id, reason);
    setBusy(false);
    if (!res.ok) {
      setRestoreError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast(`${target.name}’s account restored.`, 'success');
    setRestoreTarget(null);
  };

  const openPoints = (user: AdminUser) => {
    setPointsTarget(user);
    setPointsDelta('');
    setPointsReason('');
    setPointsError(null);
  };

  const submitPoints = async () => {
    if (!pointsTarget || busy) return;
    const delta = Number(pointsDelta);
    if (!pointsDelta.trim() || !Number.isFinite(delta) || Math.round(delta) === 0) {
      setPointsError('Enter a non-zero whole number, e.g. 10 or -5.');
      return;
    }
    const reason = pointsReason.trim();
    if (reason.length < 3) {
      setPointsError('Add a short reason for the adjustment (at least 3 characters).');
      return;
    }
    const target = pointsTarget;
    setBusy(true);
    const res = await adjustPoints(target.id, Math.round(delta), reason);
    setBusy(false);
    if (!res.ok) {
      setPointsError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    pushToast(
      `${target.name}’s ledger adjusted by ${Math.round(delta) > 0 ? '+' : ''}${Math.round(delta)} points.`,
      'success',
    );
    setPointsTarget(null);
  };

  const avatarColor = (u: AdminUser) =>
    u.role === 'volunteer' ? '#14634E' : u.role === 'citizen' ? '#B85C45' : u.role === 'admin' ? '#F2A93B' : '#5B6FA8';

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="People"
        title="Users"
        lede="Every citizen, volunteer and staff account returned by the backend. Suspend or restore access, adjust volunteer points, and see account-deletion requests raised from the apps."
        actions={
          counts.deletions > 0 ? (
            <span className="pill pill--amber pill--lg">
              <Trash2 size={14} /> {counts.deletions} deletion request{counts.deletions === 1 ? '' : 's'}
            </span>
          ) : undefined
        }
      />

      <section className="admin-stats-grid admin-stats-grid--5" aria-label="User counts">
        <AdminStat label="All accounts" value={counts.total} hint="Citizens, volunteers, staff" icon={<UsersIcon size={20} />} tone="ink" />
        <AdminStat
          label="Citizens"
          value={counts.citizens}
          hint="People asking for help"
          icon={<UserRound size={20} />}
          tone="sky"
          onClick={() => setRole('citizen')}
        />
        <AdminStat
          label="Volunteers"
          value={counts.volunteers}
          hint="People offering help"
          icon={<ShieldCheck size={20} />}
          tone="emerald"
          onClick={() => setRole('volunteer')}
        />
        <AdminStat
          label="Suspended"
          value={counts.suspended}
          hint="Signed out and hidden from matching"
          icon={<Ban size={20} />}
          tone={counts.suspended > 0 ? 'coral' : 'emerald'}
          onClick={() => setStatus('suspended')}
        />
        <AdminStat
          label="Deletion requested"
          value={counts.deletions}
          hint="Signing in again cancels the request"
          icon={<Trash2 size={20} />}
          tone={counts.deletions > 0 ? 'gold' : 'emerald'}
          onClick={() => setStatus('pending_deletion')}
        />
      </section>

      <section className="admin-card">
        <div className="request-toolbar">
          <div className="input-wrap request-toolbar__search">
            <Search size={16} className="input-wrap__icon" />
            <Input
              className="input--with-icon"
              placeholder="Search by name, email or phone…"
              aria-label="Search users"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button type="button" className="feed-toolbar__clear" aria-label="Clear search" onClick={() => setQuery('')}>
                <X size={14} />
              </button>
            )}
          </div>
          <Select aria-label="Filter by role" value={role} onChange={(e) => setRole(e.target.value as RoleFilter)}>
            <option value="all">Any role</option>
            <option value="citizen">Citizens</option>
            <option value="volunteer">Volunteers</option>
            <option value="admin">Admins</option>
            <option value="institution_reviewer">Reviewers</option>
          </Select>
          <Select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)}>
            <option value="all">Any status</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
            <option value="pending_deletion">Deletion requested</option>
            <option value="deleted">Deleted</option>
          </Select>
          {filterActive && (
            <Button variant="ghost" size="sm" leftIcon={<RotateCcw size={15} />} onClick={clearFilters}>
              Clear filters
            </Button>
          )}
        </div>

        <p className="admin-card__fine admin-card__fine--top">
          <Info size={14} /> Showing {filtered.length} of {counts.total} loaded accounts. Suspensions revoke active
          sessions; staff accounts can’t be suspended here.
        </p>

        {filtered.length === 0 ? (
          <EmptyState
            icon={<UsersIcon size={26} />}
            title="No accounts match those filters"
            body="Try clearing the search or widening the role and status filters."
            action={<Button variant="secondary" onClick={clearFilters}>Clear filters</Button>}
          />
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table admin-table--users">
              <thead>
                <tr>
                  <th>Account</th>
                  <th>Role</th>
                  <th>Contact</th>
                  <th>Status</th>
                  <th>Joined</th>
                  <th>Last seen</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((u) => {
                  const roleMeta = ROLE_META[u.role];
                  const statusMeta = STATUS_META[u.status] ?? { label: u.status, pill: 'pill--neutral' };
                  const staff = u.role === 'admin' || u.role === 'institution_reviewer';
                  return (
                    <tr key={u.id} className={cn(u.status !== 'active' && 'is-flagged')}>
                      <td>
                        <div className="user-cell">
                          <Avatar name={u.name} color={avatarColor(u)} size="sm" />
                          <span>
                            <b className="admin-table__plain">{u.name}</b>
                            <span className="admin-table__sub">{u.email || 'No email on file'}</span>
                          </span>
                        </div>
                      </td>
                      <td>
                        <span className={cn('pill', roleMeta.pill)}>{roleMeta.label}</span>
                      </td>
                      <td>
                        {u.phone ? <span>{u.phone}</span> : <span className="admin-table__muted">No phone</span>}
                        {u.preferredLanguage && (
                          <span className="admin-table__sub admin-table__sub--block">
                            Language: {u.preferredLanguage}
                          </span>
                        )}
                      </td>
                      <td>
                        <span className={cn('pill', statusMeta.pill)}>{statusMeta.label}</span>
                        {u.status === 'suspended' && (
                          <span className="admin-table__sub admin-table__sub--block admin-table__sub--wrap">
                            {u.suspendReason ? `Reason: ${u.suspendReason}` : 'No reason recorded.'}
                            {u.suspendedUntil
                              ? ` · until ${formatDate(u.suspendedUntil)} ${formatTime(u.suspendedUntil)}`
                              : ' · until manually restored'}
                          </span>
                        )}
                        {u.status === 'pending_deletion' && (
                          <span className="admin-table__sub admin-table__sub--block">
                            {u.deletionScheduledFor
                              ? `Scheduled ${formatDate(u.deletionScheduledFor)}`
                              : 'Deletion scheduled'}
                          </span>
                        )}
                      </td>
                      <td className="is-nowrap">
                        {formatDate(u.joinedAt)}
                        <span className="admin-table__sub admin-table__sub--block">{timeAgo(u.joinedAt)}</span>
                      </td>
                      <td className="is-nowrap">
                        {u.lastSeenAt ? (
                          <>
                            {formatDate(u.lastSeenAt)}
                            <span className="admin-table__sub admin-table__sub--block">{timeAgo(u.lastSeenAt)}</span>
                          </>
                        ) : (
                          <span className="admin-table__muted">Never</span>
                        )}
                      </td>
                      <td>
                        <div className="row-actions">
                          {u.role === 'volunteer' && (
                            <Button variant="secondary" size="sm" leftIcon={<Award size={14} />} onClick={() => openPoints(u)}>
                              Points
                            </Button>
                          )}
                          {!staff && u.status === 'active' && (
                            <Button variant="danger-soft" size="sm" leftIcon={<Ban size={14} />} onClick={() => openSuspend(u)}>
                              Suspend
                            </Button>
                          )}
                          {u.status === 'suspended' && (
                            <Button variant="secondary" size="sm" leftIcon={<CheckCircle2 size={14} />} onClick={() => openRestore(u)}>
                              Restore
                            </Button>
                          )}
                          {u.status === 'pending_deletion' && (
                            <span className="row-actions__note">
                              <Trash2 size={13} /> Signing in again cancels deletion
                            </span>
                          )}
                          {staff && u.status === 'active' && <span className="row-actions__note">Protected staff account</span>}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Suspend modal */}
      <Modal
        open={Boolean(suspendTarget)}
        onClose={() => setSuspendTarget(null)}
        size="md"
        eyebrow="Account action"
        title={suspendTarget ? `Suspend ${suspendTarget.name}?` : ''}
        footer={
          <>
            <Button variant="ghost" onClick={() => setSuspendTarget(null)} disabled={busy}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={busy}
              leftIcon={!busy ? <Ban size={16} /> : undefined}
              onClick={() => void submitSuspend()}
            >
              Suspend account
            </Button>
          </>
        }
      >
        {suspendTarget && (
          <div className="resolve-form">
            <InlineNotice tone="warning" icon={<AlertTriangle size={17} />} title="What suspension does">
              Active sessions for {suspendTarget.name} are revoked immediately.
              {suspendTarget.role === 'volunteer'
                ? ' Their availability and SOS opt-in are switched off, so they disappear from matching.'
                : ' Their account is blocked from signing in or using HelpX until restored.'}{' '}
              Their past records are kept.
            </InlineNotice>

            <Field label="Reason for suspension" hint="At least 3 characters. Shown to the user in a notification." error={suspendError ?? undefined}>
              <Textarea
                rows={3}
                maxLength={220}
                value={suspendReason}
                onChange={(e) => {
                  setSuspendReason(e.target.value);
                  setSuspendError(null);
                }}
                placeholder="e.g. Asked a citizen for cash payment after a task — zero-tolerance policy."
              />
            </Field>

            <Field label="How long?" hint="Temporary suspensions lift automatically when they expire. Permanent suspensions stay until an admin restores the account.">
              <Select value={suspendHours} onChange={(e) => setSuspendHours(e.target.value)}>
                {SUSPEND_DURATIONS.map((d) => (
                  <option key={d.value} value={d.value}>
                    {d.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        )}
      </Modal>

      {/* Restore modal */}
      <Modal
        open={Boolean(restoreTarget)}
        onClose={() => setRestoreTarget(null)}
        size="sm"
        eyebrow="Account action"
        title={restoreTarget ? `Restore ${restoreTarget.name}?` : ''}
        footer={
          <>
            <Button variant="ghost" onClick={() => setRestoreTarget(null)} disabled={busy}>
              Cancel
            </Button>
            <Button
              loading={busy}
              leftIcon={!busy ? <CheckCircle2 size={16} /> : undefined}
              onClick={() => void submitRestore()}
            >
              Restore account
            </Button>
          </>
        }
      >
        {restoreTarget && (
          <div className="resolve-form">
            <p className="modal-fine">
              {restoreTarget.name} will be able to sign in again. Availability and SOS alerts stay off until they turn
              them back on themselves.
            </p>
            <Field label="Reason for restoring" hint="Recorded on the audit trail. At least 3 characters." error={restoreError ?? undefined}>
              <Textarea
                rows={3}
                maxLength={220}
                value={restoreReason}
                onChange={(e) => {
                  setRestoreReason(e.target.value);
                  setRestoreError(null);
                }}
                placeholder="e.g. Appeal reviewed. Warning issued; account restored with a note on file."
              />
            </Field>
          </div>
        )}
      </Modal>

      {/* Points adjustment modal */}
      <Modal
        open={Boolean(pointsTarget)}
        onClose={() => {
          if (!busy) setPointsTarget(null);
        }}
        size="md"
        eyebrow="Manual adjustment"
        title={pointsTarget ? `Adjust ${pointsTarget.name}’s points` : ''}
        footer={
          <>
            <Button variant="ghost" disabled={busy} onClick={() => setPointsTarget(null)}>
              Cancel
            </Button>
            <Button
              loading={busy}
              leftIcon={!busy ? <Award size={16} /> : undefined}
              onClick={() => void submitPoints()}
            >
              {busy ? 'Saving…' : 'Apply adjustment'}
            </Button>
          </>
        }
      >
        {pointsTarget && (
          <div className="resolve-form">
            <InlineNotice tone="info" icon={<Info size={17} />}>
              The accounts list doesn’t include the volunteer’s live points balance. This adjustment is written to their
              points ledger and notifications with your reason.
            </InlineNotice>

            <div className="redeem-confirm__rows">
              <div className="is-total">
                <span>Adjustment</span>
                <b>
                  {pointsDelta.trim() && Number.isFinite(Number(pointsDelta)) && Math.round(Number(pointsDelta)) !== 0
                    ? `${Number(pointsDelta) > 0 ? '+' : ''}${Math.round(Number(pointsDelta))} pts`
                    : '—'}
                </b>
              </div>
            </div>

            <Field label="Points to add or subtract" hint="Whole number, up to ±10,000. Use a minus sign to deduct, e.g. -10." error={pointsError ?? undefined}>
              <Input
                type="number"
                step={1}
                value={pointsDelta}
                onChange={(e) => {
                  setPointsDelta(e.target.value);
                  setPointsError(null);
                }}
                placeholder="e.g. 10 or -5"
              />
            </Field>
            <div className="preset-chips">
              {[25, 10, 5, -5, -10].map((n) => (
                <button
                  key={n}
                  type="button"
                  className={cn('preset-chip', pointsDelta === String(n) && 'is-active')}
                  onClick={() => {
                    setPointsDelta(String(n));
                    setPointsError(null);
                  }}
                >
                  {n > 0 ? `+${n}` : n} pts
                </button>
              ))}
            </div>
            <Field label="Reason for the adjustment" hint="Shown to the volunteer in their ledger and notifications. At least 3 characters.">
              <Textarea
                rows={2}
                maxLength={200}
                value={pointsReason}
                onChange={(e) => {
                  setPointsReason(e.target.value);
                  setPointsError(null);
                }}
                placeholder="e.g. Bonus for helping at the community library event."
              />
            </Field>
            <p className="modal-fine">
              <Info size={13} /> Positive adjustments add to lifetime earned; all adjustments appear in the volunteer’s
              points ledger with this reason.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
