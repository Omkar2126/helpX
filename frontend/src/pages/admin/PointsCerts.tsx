import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BadgeCheck,
  Ban,
  CheckCircle2,
  Download,
  Eye,
  FileBadge2,
  Info,
  Medal,
  Search,
  ShieldCheck,
  Sparkles,
  Star,
  TrendingUp,
  Trophy,
  UserRound,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Avatar, Button, EmptyState, Field, InlineNotice, Input, Modal, Segmented, Select, Textarea } from '../../components/ui';
import { CertificateArtwork } from '../../components/CertificateArtwork';
import { downloadCertificatePdf } from '../../lib/certificate';
import { AdminHead, AdminStat } from './parts';
import { cn, formatDate, formatNumber, timeAgo } from '../../lib/utils';
import type { AdminUser, IssuedCertificate } from '../../types';

type Tab = 'volunteers' | 'certificates' | 'ledger';
type CertView = 'all' | 'valid' | 'revoked';

interface CertRow extends IssuedCertificate {
  source: 'seed' | 'redeemed';
}

const LEDGER_DOT: Record<string, string> = {
  'points.adjusted': 'violet',
  'certificate.issued': 'gold',
  'certificate.revoked': 'rose',
};

export function AdminPointsCerts() {
  const pushToast = useToastStore((s) => s.push);

  const adminUsers = useAppStore((s) => s.adminUsers);
  const adminCertificates = useAppStore((s) => s.adminCertificates);
  const volunteerCertificates = useAppStore((s) => s.volunteer.certificates);
  const volunteerLedger = useAppStore((s) => s.volunteer.ledger);
  const adminActions = useAppStore((s) => s.adminActions);
  const adjustPoints = useAppStore((s) => s.adminAdjustPoints);
  

  const [tab, setTab] = useState<Tab>('volunteers');
  const [query, setQuery] = useState('');
  const [certView, setCertView] = useState<CertView>('all');
  const [preview, setPreview] = useState<CertRow | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<CertRow | null>(null);
  const [revokeBusy, setRevokeBusy] = useState(false);

  const [pointsTarget, setPointsTarget] = useState<AdminUser | null>(null);
  const [pointsDelta, setPointsDelta] = useState('');
  const [pointsReason, setPointsReason] = useState('');
  const [pointsError, setPointsError] = useState<string | null>(null);
  const [pointsBusy, setPointsBusy] = useState(false);

  const volunteers = useMemo(
    () =>
      adminUsers
        .filter((u) => u.role === 'volunteer')
        .slice()
        .sort((a, b) => (b.points ?? 0) - (a.points ?? 0) || (b.tasks ?? 0) - (a.tasks ?? 0)),
    [adminUsers],
  );

  const certs = useMemo<CertRow[]>(() => {
    const seen = new Set<string>();
    const rows: CertRow[] = [];
    adminCertificates.forEach((c) => {
      if (seen.has(c.certificateNo)) return;
      seen.add(c.certificateNo);
      rows.push({ ...c, source: 'seed' });
    });
    volunteerCertificates.forEach((c) => {
      if (seen.has(c.certificateNo)) return;
      seen.add(c.certificateNo);
      rows.push({ ...c, source: 'redeemed' });
    });
    return rows.sort((a, b) => new Date(b.issuedAt).getTime() - new Date(a.issuedAt).getTime());
  }, [adminCertificates, volunteerCertificates]);

  const pointsActions = useMemo(
    () => adminActions.filter((a) => ['points.adjusted', 'certificate.issued', 'certificate.revoked'].includes(a.action)),
    [adminActions],
  );

  const totals = useMemo(() => {
    const outstanding = volunteers.reduce((sum, u) => sum + (u.points ?? 0), 0);
    const lifetimeTasks = volunteers.reduce((sum, u) => sum + (u.tasks ?? 0), 0);
    return {
      outstanding,
      lifetimeTasks,
      valid: certs.filter((c) => c.status === 'valid').length,
      revoked: certs.filter((c) => c.status === 'revoked').length,
      avg: volunteers.length ? Math.round(outstanding / volunteers.length) : 0,
    };
  }, [volunteers, certs]);

  const q = query.trim().toLowerCase();

  const filteredVolunteers = useMemo(
    () =>
      volunteers.filter((u) =>
        q ? `${u.name} ${u.email} ${u.area} ${u.verificationCode ?? ''}`.toLowerCase().includes(q) : true,
      ),
    [volunteers, q],
  );

  const filteredCerts = useMemo(
    () =>
      certs
        .filter((c) => (certView === 'all' ? true : c.status === certView))
        .filter((c) =>
          q
            ? `${c.recipientName} ${c.title} ${c.certificateNo}`.toLowerCase().includes(q)
            : true,
        ),
    [certs, certView, q],
  );

  const topThree = volunteers.slice(0, 3);

  /* ── Points adjustment ── */

  const openPoints = (u: AdminUser) => {
    setPointsTarget(u);
    setPointsDelta('');
    setPointsReason('');
    setPointsError(null);
  };

  const parsedDelta = pointsDelta.trim() && Number.isFinite(Number(pointsDelta)) ? Math.round(Number(pointsDelta)) : 0;

  const submitPoints = () => {
    if (!pointsTarget) return;
    if (!pointsDelta.trim() || !Number.isFinite(Number(pointsDelta)) || parsedDelta === 0) {
      setPointsError('Enter a non-zero whole number, e.g. 10 or -5.');
      return;
    }
    if (pointsReason.trim().length < 3) {
      setPointsError('Add a short reason for the adjustment (at least 3 characters).');
      return;
    }
    setPointsBusy(true);
    window.setTimeout(async () => {
      const res = await adjustPoints(pointsTarget.id, parsedDelta, pointsReason.trim());
      setPointsBusy(false);
      if (!res.ok) {
        setPointsError(res.error);
        return;
      }
      pushToast(
        `${pointsTarget.name}’s balance adjusted by ${parsedDelta > 0 ? '+' : ''}${parsedDelta} points.`,
        'success',
      );
      setPointsTarget(null);
    }, 350);
  };

  /* ── Certificates ── */

  const download = (cert: CertRow) => {
    if (cert.status === 'revoked') {
      pushToast('Revoked certificates can’t be downloaded.', 'error');
      return;
    }
    try {
      downloadCertificatePdf(cert);
      pushToast('Certificate PDF downloaded.', 'success');
    } catch {
      pushToast('The PDF couldn’t be generated in this browser. Try again.', 'error');
    }
  };

  const submitRevoke = () => {
    if (!revokeTarget) return;
    setRevokeBusy(true);
    window.setTimeout(() => {
      setRevokeBusy(false);
      pushToast('Certificate revocation is not available in this prototype — the certificate stays valid in the volunteer’s wallet.', 'info');
      setRevokeTarget(null);
    }, 350);
  };

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Programme"
        title="Points &amp; certificates"
        lede="Volunteer balances, certificate issuance and the points audit trail. Points are earned only on confirmed tasks; admins can correct balances and revoke certificates with a full record of why."
        actions={
          <span className="pill pill--violet pill--lg">
            <Sparkles size={15} /> {formatNumber(totals.outstanding)} points outstanding
          </span>
        }
      />

      <section className="admin-stats-grid admin-stats-grid--5" aria-label="Programme totals">
        <AdminStat
          label="Points outstanding"
          value={formatNumber(totals.outstanding)}
          hint={`${volunteers.length} volunteer wallet${volunteers.length === 1 ? '' : 's'}`}
          icon={<TrendingUp size={20} />}
          tone="violet"
        />
        <AdminStat
          label="Average balance"
          value={`${totals.avg} pts`}
          hint="Across all volunteers"
          icon={<Medal size={20} />}
          tone="gold"
        />
        <AdminStat
          label="Tasks completed"
          value={formatNumber(totals.lifetimeTasks)}
          hint="Confirmed by citizens"
          icon={<CheckCircle2 size={20} />}
          tone="emerald"
        />
        <AdminStat
          label="Valid certificates"
          value={totals.valid}
          hint={`${certs.length} issued in total`}
          icon={<Award size={20} />}
          tone="sky"
        />
        <AdminStat
          label="Revoked"
          value={totals.revoked}
          hint={totals.revoked > 0 ? 'Remain in wallets, can’t be downloaded' : 'None revoked'}
          icon={<Ban size={20} />}
          tone={totals.revoked > 0 ? 'coral' : 'emerald'}
        />
      </section>

      <div className="admin-toolbar admin-toolbar--stack">
        <Segmented<Tab>
          ariaLabel="Points and certificates sections"
          value={tab}
          onChange={(next) => {
            setTab(next);
            setQuery('');
          }}
          options={[
            { value: 'volunteers', label: 'Volunteer points', count: volunteers.length },
            { value: 'certificates', label: 'Certificates', count: certs.length },
            { value: 'ledger', label: 'Adjustment log', count: pointsActions.length },
          ]}
        />

        {tab !== 'ledger' && (
          <div className="admin-toolbar__row">
            <div className="input-wrap points-search">
              <Search size={16} className="input-wrap__icon" />
              <Input
                className="input--with-icon"
                aria-label={tab === 'volunteers' ? 'Search volunteers' : 'Search certificates'}
                placeholder={tab === 'volunteers' ? 'Search volunteers by name, area or ID…' : 'Search by recipient, title or certificate number…'}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              {query && (
                <button type="button" className="feed-toolbar__clear" aria-label="Clear search" onClick={() => setQuery('')}>
                  <X size={14} />
                </button>
              )}
            </div>
            {tab === 'certificates' && (
              <Segmented<CertView>
                ariaLabel="Certificate status"
                size="sm"
                value={certView}
                onChange={setCertView}
                options={[
                  { value: 'all', label: 'All', count: certs.length },
                  { value: 'valid', label: 'Valid', count: totals.valid },
                  { value: 'revoked', label: 'Revoked', count: totals.revoked },
                ]}
              />
            )}
          </div>
        )}
      </div>

      {/* ── Volunteer points ── */}
      {tab === 'volunteers' && (
        <>
          <InlineNotice tone="info" icon={<Info size={17} />} title="How adjustments work">
            Manual adjustments need a written reason, appear immediately in the volunteer’s ledger and notifications,
            and are kept on the audit trail. Points never go below zero; customers cannot be adjusted here — only
            verified and student volunteers.
          </InlineNotice>

          {filteredVolunteers.length === 0 ? (
            <EmptyState
              icon={<Search size={26} />}
              title="No volunteers match that search"
              body="Try a different name, area or volunteer ID."
              action={<Button variant="secondary" onClick={() => setQuery('')}>Clear search</Button>}
            />
          ) : (
            <>
              <section className="podium-grid" aria-label="Top volunteers">
                {topThree.map((u, i) => (
                  <article key={u.id} className={cn('podium-card', `podium-card--${i + 1}`)}>
                    <span className="podium-card__rank">
                      {i === 0 ? <Trophy size={18} /> : i === 1 ? <Medal size={18} /> : <Award size={18} />}
                      #{i + 1}
                    </span>
                    <Avatar name={u.name} color={i === 0 ? '#F2A93B' : i === 1 ? '#14634E' : '#8A5E9E'} size="lg" />
                    <div className="podium-card__copy">
                      <b>{u.name}</b>
                      <small>
                        {u.area} · {u.accountType === 'student' ? 'Student' : 'Adult'}
                      </small>
                    </div>
                    <div className="podium-card__stats">
                      <span>
                        <b>{formatNumber(u.points ?? 0)}</b>
                        <small>points</small>
                      </span>
                      <span>
                        <b>{u.tasks ?? 0}</b>
                        <small>tasks</small>
                      </span>
                    </div>
                    <Button variant="secondary" size="sm" onClick={() => openPoints(u)}>
                      Adjust points
                    </Button>
                  </article>
                ))}
              </section>

              <section className="admin-card">
                <div className="admin-card__head">
                  <div>
                    <p className="eyebrow">Wallets</p>
                    <h2 className="admin-card__title">All volunteers</h2>
                  </div>
                  <span className="pill pill--neutral">{filteredVolunteers.length} shown</span>
                </div>

                <div className="admin-table-wrap">
                  <table className="admin-table admin-table--users">
                    <thead>
                      <tr>
                        <th>Volunteer</th>
                        <th>Type</th>
                        <th>Status</th>
                        <th>Tasks</th>
                        <th>Balance</th>
                        <th>Certificates</th>
                        <th>Joined</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredVolunteers.map((u) => {
                        const ownCerts = certs.filter(
                          (c) => c.recipientName === u.id || (u.id === 'v-self' && c.source === 'redeemed') || c.recipientName === u.name,
                        );
                        return (
                          <tr key={u.id} className={cn(u.status !== 'active' && 'is-flagged')}>
                            <td>
                              <div className="user-cell">
                                <Avatar name={u.name} color={u.accountType === 'student' ? '#8A5E9E' : '#14634E'} size="sm" />
                                <span>
                                  <b className="admin-table__plain">{u.name}</b>
                                  <span className="admin-table__sub">{u.area}</span>
                                  <span className="admin-table__sub">{u.verificationCode ?? u.email}</span>
                                </span>
                              </div>
                            </td>
                            <td>
                              <span className={cn('pill', u.accountType === 'student' ? 'pill--violet' : 'pill--emerald')}>
                                {u.accountType === 'student' ? 'Student' : 'Adult'}
                              </span>
                            </td>
                            <td>
                              <span
                                className={cn(
                                  'pill',
                                  u.status === 'active' ? 'pill--emerald' : u.status === 'suspended' ? 'pill--coral' : 'pill--amber',
                                )}
                              >
                                {u.status === 'active' ? 'Active' : u.status === 'suspended' ? 'Suspended' : 'Deletion requested'}
                              </span>
                            </td>
                            <td>{u.tasks ?? 0}</td>
                            <td>
                              <b className="admin-table__plain">{formatNumber(u.points ?? 0)} pts</b>
                            </td>
                            <td>
                              {ownCerts.length > 0 ? (
                                <span className="pill pill--gold">
                                  <Award size={12} /> {ownCerts.length}
                                </span>
                              ) : (
                                <span className="admin-table__muted">None</span>
                              )}
                            </td>
                            <td className="is-nowrap">{formatDate(u.joinedAt)}</td>
                            <td>
                              <div className="row-actions">
                                <Button variant="secondary" size="sm" leftIcon={<TrendingUp size={14} />} onClick={() => openPoints(u)}>
                                  Adjust
                                </Button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </>
      )}

      {/* ── Certificates ── */}
      {tab === 'certificates' && (
        <>
          <InlineNotice tone="warning" icon={<ShieldCheck size={17} />} title="Certificates are verifiable records">
            Revoking marks a certificate invalid in the volunteer’s wallet and in this registry; it stays on record and
            can’t be downloaded. Points already spent are not refunded automatically — use a manual points adjustment if
            a revocation was HelpX’s error.
          </InlineNotice>

          {filteredCerts.length === 0 ? (
            <EmptyState
              icon={<Award size={26} />}
              title="No certificates in this view"
              body="Certificates appear here the moment a volunteer redeems one, alongside seeded records."
              action={
                certView !== 'all' || query ? (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setCertView('all');
                      setQuery('');
                    }}
                  >
                    Clear filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <div className="admin-card">
              <div className="admin-table-wrap">
                <table className="admin-table admin-table--certs">
                  <thead>
                    <tr>
                      <th>Certificate</th>
                      <th>Recipient</th>
                      <th>Issued</th>
                      <th>Points</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCerts.map((c) => (
                      <tr key={c.certificateNo} className={cn(c.status === 'revoked' && 'is-flagged')}>
                        <td>
                          <div className="cert-cell">
                            <span className={cn('cert-cell__seal', c.status === 'revoked' && 'is-revoked')}>
                              {c.status === 'revoked' ? <Ban size={17} /> : <FileBadge2 size={17} />}
                            </span>
                            <span>
                              <b className="admin-table__title">{c.title}</b>
                              <span className="admin-table__sub">{c.certificateNo}</span>
                            </span>
                          </div>
                        </td>
                        <td>
                          <b className="admin-table__plain">{c.recipientName}</b>
                          <span className="admin-table__sub admin-table__sub--block">
                            {c.source === 'redeemed' ? 'Redeemed in this demo' : 'Seeded record'}
                          </span>
                        </td>
                        <td className="is-nowrap">
                          {formatDate(c.issuedAt)}
                          <span className="admin-table__sub admin-table__sub--block">{timeAgo(c.issuedAt)}</span>
                        </td>
                        <td>{c.pointsSpent} pts</td>
                        <td>
                          <span className={cn('pill', c.status === 'revoked' ? 'pill--coral' : 'pill--emerald')}>
                            {c.status === 'revoked' ? (
                              <>
                                <Ban size={12} /> Revoked
                              </>
                            ) : (
                              <>
                                <BadgeCheck size={12} /> Valid
                              </>
                            )}
                          </span>
                        </td>
                        <td>
                          <div className="row-actions">
                            <Button variant="secondary" size="sm" leftIcon={<Eye size={14} />} onClick={() => setPreview(c)}>
                              View
                            </Button>
                            {c.status === 'valid' && (
                              <Button variant="ghost" size="sm" leftIcon={<Download size={14} />} onClick={() => download(c)}>
                                PDF
                              </Button>
                            )}
                            {c.status === 'valid' && (
                              <Button
                                variant="secondary"
                                size="sm"
                                leftIcon={<Info size={14} />}
                                onClick={() => pushToast('Certificate revocation is not available in this prototype.', 'info')}
                              >
                                Revoke
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      {/* ── Adjustment log ── */}
      {tab === 'ledger' && (
        <div className="admin-cols">
          <div className="admin-col-main">
            <section className="admin-card">
              <div className="admin-card__head">
                <div>
                  <p className="eyebrow">Audit trail</p>
                  <h2 className="admin-card__title">Points &amp; certificate actions</h2>
                </div>
                <span className="pill pill--neutral">{pointsActions.length} records</span>
              </div>

              {pointsActions.length === 0 ? (
                <EmptyState
                  icon={<Sparkles size={26} />}
                  title="No points or certificate actions yet"
                  body="Manual adjustments, certificate redemptions and revocations will be listed here with who did them and why."
                />
              ) : (
                <ul className="points-log">
                  {pointsActions.map((a) => (
                    <li key={a.id} className="points-log__row">
                      <span className={cn('admin-activity__dot', `admin-activity__dot--${LEDGER_DOT[a.action] ?? 'neutral'}`)} />
                      <div className="points-log__copy">
                        <b>{a.entity}</b>
                        <p>{a.detail}</p>
                        <small>
                          {a.actor} · {formatDate(a.at)} at {timeAgo(a.at)}
                        </small>
                      </div>
                      <span className={cn('pill', a.action === 'points.adjusted' ? 'pill--violet' : a.action === 'certificate.issued' ? 'pill--gold' : 'pill--coral')}>
                        {a.action === 'points.adjusted' ? 'Adjustment' : a.action === 'certificate.issued' ? 'Issued' : 'Revoked'}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <aside className="admin-col-side">
            <section className="admin-card admin-card--dark">
              <span className="admin-card__dark-pill">
                <Star size={14} /> Programme rules
              </span>
              <h2 className="admin-card__title">How volunteers earn</h2>
              <ul className="dark-list">
                <li>Every category has a base point value; urgent requests add 5.</li>
                <li>5-star feedback adds a bonus; 4 stars adds a smaller one. Safety-flagged tasks earn no bonus.</li>
                <li>Certificates deduct their point cost the moment they are issued.</li>
                <li>Manual adjustments are always written to the volunteer’s ledger with the reason.</li>
              </ul>
            </section>

            <section className="admin-card">
              <h2 className="admin-card__title">Arjun’s recent ledger</h2>
              <p className="admin-card__fine admin-card__fine--top">
                <UserRound size={14} /> Demo volunteer · {volunteerLedger.length} entries
              </p>
              <ul className="mini-ledger">
                {volunteerLedger.slice(0, 6).map((l) => (
                  <li key={l.id}>
                    <div>
                      <b>{l.title}</b>
                      <small>
                        {formatDate(l.at)}
                        {l.detail ? ` · ${l.detail}` : ''}
                      </small>
                    </div>
                    <span className={cn('mini-ledger__pts', l.points < 0 ? 'is-negative' : 'is-positive')}>
                      {l.points > 0 ? '+' : ''}
                      {l.points}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </aside>
        </div>
      )}

      {/* ── Points adjustment modal ── */}
      <Modal
        open={Boolean(pointsTarget)}
        onClose={() => {
          if (!pointsBusy) setPointsTarget(null);
        }}
        size="md"
        eyebrow="Manual adjustment"
        title={pointsTarget ? `Adjust ${pointsTarget.name}’s points` : ''}
        footer={
          <>
            <Button variant="ghost" disabled={pointsBusy} onClick={() => setPointsTarget(null)}>
              Cancel
            </Button>
            <Button loading={pointsBusy} leftIcon={!pointsBusy ? <TrendingUp size={16} /> : undefined} onClick={submitPoints}>
              {pointsBusy ? 'Saving…' : 'Apply adjustment'}
            </Button>
          </>
        }
      >
        {pointsTarget && (
          <div className="resolve-form">
            <div className="redeem-confirm__rows">
              <div>
                <span>Current balance</span>
                <b>{formatNumber(pointsTarget.points ?? 0)} pts</b>
              </div>
              <div>
                <span>Adjustment</span>
                <b>
                  {pointsDelta.trim() && Number.isFinite(Number(pointsDelta))
                    ? `${parsedDelta > 0 ? '+' : ''}${parsedDelta} pts`
                    : '—'}
                </b>
              </div>
              <div className="is-total">
                <span>Balance after adjustment</span>
                <b>{formatNumber(Math.max(0, (pointsTarget.points ?? 0) + parsedDelta))} pts</b>
              </div>
            </div>

            <Field
              label="Points to add or subtract"
              hint="Whole number. Use a minus sign to deduct, e.g. -10. Balances never go below zero."
              error={pointsError ?? undefined}
            >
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
              ledger immediately.
            </p>
          </div>
        )}
      </Modal>

      {/* ── Certificate preview modal ── */}
      <Modal
        open={Boolean(preview)}
        onClose={() => setPreview(null)}
        size="lg"
        eyebrow={preview ? `Certificate · ${preview.certificateNo}` : undefined}
        title={preview?.title}
        footer={
          preview && (
            <>
              <Button variant="ghost" onClick={() => setPreview(null)}>
                Close
              </Button>
              {preview.status === 'valid' && (
                <Button leftIcon={<Download size={16} />} onClick={() => download(preview)}>
                  Download PDF
                </Button>
              )}
            </>
          )
        }
      >
        {preview && (
          <div className="cert-preview">
            {preview.status === 'revoked' && (
              <InlineNotice tone="danger" icon={<AlertTriangle size={17} />} title="This certificate has been revoked">
                It remains in the registry for the record but is no longer valid or downloadable.
              </InlineNotice>
            )}
            <CertificateArtwork cert={preview} />
            <p className="modal-fine">
              <BadgeCheck size={13} /> Issued to {preview.recipientName} on {formatDate(preview.issuedAt)} ·{' '}
              {preview.pointsSpent} points · {preview.source === 'redeemed' ? 'Redeemed in this demo' : 'Seeded registry record'}
            </p>
          </div>
        )}
      </Modal>

      {/* ── Revoke modal ── */}
      <Modal
        open={Boolean(revokeTarget)}
        onClose={() => {
          if (!revokeBusy) setRevokeTarget(null);
        }}
        size="sm"
        eyebrow="Certificate registry"
        title={revokeTarget ? `Revoke ${revokeTarget.certificateNo}?` : ''}
        footer={
          <>
            <Button variant="ghost" disabled={revokeBusy} onClick={() => setRevokeTarget(null)}>
              Keep certificate valid
            </Button>
            <Button variant="danger" loading={revokeBusy} leftIcon={!revokeBusy ? <Ban size={16} /> : undefined} onClick={submitRevoke}>
              {revokeBusy ? 'Revoking…' : 'Revoke certificate'}
            </Button>
          </>
        }
      >
        {revokeTarget && (
          <div className="resolve-form">
            <div className="resolve-summary">
              <span className="cert-cell__seal is-revoked">
                <FileBadge2 size={18} />
              </span>
              <div>
                <b>
                  {revokeTarget.title} · {revokeTarget.recipientName}
                </b>
                <small>
                  {revokeTarget.certificateNo} · issued {formatDate(revokeTarget.issuedAt)}
                </small>
              </div>
            </div>
            <InlineNotice tone="warning" icon={<AlertTriangle size={17} />} title="This can’t be undone from the console">
              The volunteer keeps the record in their wallet but it is marked revoked and can’t be downloaded or
              verified. This action is written to the audit trail under your name.
            </InlineNotice>
            <p className="modal-fine">
              <Info size={13} /> If the revocation was HelpX’s mistake, add a manual points adjustment for{' '}
              {revokeTarget.pointsSpent} points from the Volunteer points tab.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
