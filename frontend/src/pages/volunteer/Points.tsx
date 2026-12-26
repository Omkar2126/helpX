import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Award,
  BadgeCheck,
  Check,
  CheckCircle2,
  Download,
  Eye,
  HeartHandshake,
  Info,
  Lock,
  RotateCcw,
  Sparkles,
  Star,
  Sun,
  TrendingUp,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Button, InlineNotice, Modal } from '../../components/ui';
import { CertificateArtwork } from '../../components/CertificateArtwork';
import { downloadCertificatePdf } from '../../lib/certificate';
import { cn, formatDate, formatNumber, timeAgo } from '../../lib/utils';
import type { BadgeDef, CertificateDef, IssuedCertificate, LedgerEntry } from '../../types';

const BADGE_ICONS: Record<BadgeDef['icon'], typeof Star> = {
  spark: Sparkles,
  hand: HeartHandshake,
  shield: BadgeCheck,
  star: Star,
  heart: HeartHandshake,
  sun: Sun,
};

const LEDGER_ICONS: Record<LedgerEntry['kind'], typeof Star> = {
  task: HeartHandshake,
  bonus: Star,
  redemption: Award,
  adjustment: RotateCcw,
  reversal: RotateCcw,
};

function LedgerRow({ entry }: { entry: LedgerEntry }) {
  const Icon = LEDGER_ICONS[entry.kind];
  const negative = entry.points < 0;
  return (
    <li className="ledger-row">
      <span className={cn('ledger-row__icon', `ledger-row__icon--${entry.kind}`)}>
        <Icon size={17} />
      </span>
      <div className="ledger-row__copy">
        <b>{entry.title}</b>
        {entry.detail && <small>{entry.detail}</small>}
        <span className="ledger-row__date">
          {formatDate(entry.at)} · {timeAgo(entry.at)}
        </span>
      </div>
      <span className={cn('ledger-row__pts', negative ? 'is-negative' : 'is-positive')}>
        {entry.points > 0 ? '+' : ''}
        {formatNumber(entry.points)}
        <small>pts</small>
      </span>
    </li>
  );
}

export function VolunteerPoints() {
  const pushToast = useToastStore((s) => s.push);
  const volunteer = useAppStore((s) => s.volunteer);
  const settings = useAppStore((s) => s.settings);
  const redeemCertificate = useAppStore((s) => s.redeemCertificate);
  const rewards = useAppStore((s) => s.rewards);
  const profile = volunteer.profile;

  const [redeemTarget, setRedeemTarget] = useState<CertificateDef | null>(null);
  const [redeemError, setRedeemError] = useState<string | null>(null);
  const [redeeming, setRedeeming] = useState(false);
  const [previewCert, setPreviewCert] = useState<IssuedCertificate | null>(null);
  const [issuedFlash, setIssuedFlash] = useState<IssuedCertificate | null>(null);
  const [ledgerFilter, setLedgerFilter] = useState<'all' | 'earned' | 'spent'>('all');

  const earnedBadges = volunteer.badges.filter((b) => b.earned).length;
  const earnedCertCount = volunteer.certificates.filter((c) => c.status === 'valid').length;

  const nextCert = useMemo(
    () =>
      rewards.find((def) => profile.tasksCompleted < def.minTasks || profile.points < def.pointsCost) ??
      null,
    [profile.tasksCompleted, profile.points],
  );

  const ledger = useMemo(() => {
    if (ledgerFilter === 'earned') return volunteer.ledger.filter((l) => l.points > 0);
    if (ledgerFilter === 'spent') return volunteer.ledger.filter((l) => l.points < 0);
    return volunteer.ledger;
  }, [volunteer.ledger, ledgerFilter]);

  const openRedeem = (def: CertificateDef) => {
    setRedeemTarget(def);
    setRedeemError(null);
  };

  const confirmRedeem = () => {
    if (!redeemTarget) return;
    setRedeeming(true);
    setRedeemError(null);
    window.setTimeout(async () => {
      const res = await redeemCertificate(redeemTarget.id);
      setRedeeming(false);
      if (!res.ok) {
        setRedeemError(res.error);
        return;
      }
      const cert = res.data;
      setRedeemTarget(null);
      if (cert) {
        setIssuedFlash(cert);
        setPreviewCert(cert);
        pushToast(`“${cert.title}” is ready. Certificate no. ${cert.certificateNo}.`, 'success');
      }
    }, 450);
  };

  const download = (cert: IssuedCertificate) => {
    if (cert.status === 'revoked') {
      pushToast('This certificate was revoked and can’t be downloaded.', 'error');
      return;
    }
    try {
      downloadCertificatePdf(cert);
      pushToast('Your certificate PDF has been downloaded.', 'success');
    } catch {
      pushToast('The PDF couldn’t be generated in this browser. Try again.', 'error');
    }
  };

  return (
    <div className="page-stack vol-points">
      <header className="page-head">
        <div>
          <p className="eyebrow">Points &amp; certificates</p>
          <h1 className="page-title">Your kindness, tallied</h1>
          <p className="page-lede">
            Every confirmed task earns points. Turn them into signed certificates for college, work or simply as a
            keepsake of what you gave back.
          </p>
        </div>
        <Link to="/volunteer/tasks" className="btn btn--secondary btn--md">
          <span className="btn__icon">
            <ArrowLeft size={16} />
          </span>
          <span className="btn__label">My tasks</span>
        </Link>
      </header>

      {/* ── Balance hero ── */}
      <section className="points-hero">
        <div className="points-hero__balance">
          <p className="eyebrow eyebrow--light">Available to redeem</p>
          <div className="points-hero__number">
            {formatNumber(profile.points)}
            <span>pts</span>
          </div>
          <p className="points-hero__sub">
            {profile.tasksCompleted} tasks confirmed · {earnedBadges} of {volunteer.badges.length} badges earned
          </p>
          <div className="points-hero__chips">
            <span className="points-chip">
              <TrendingUp size={14} /> {formatNumber(profile.lifetimeEarned)} earned overall
            </span>
            <span className="points-chip">
              <Award size={14} /> {earnedCertCount} certificate{earnedCertCount === 1 ? '' : 's'} issued
            </span>
          </div>
        </div>
        <div className="points-hero__next">
          {nextCert ? (
            <>
              <span className="points-hero__next-kicker">
                <Sparkles size={14} /> Next unlock
              </span>
              <b>{nextCert.title}</b>
              <div className="points-hero__bars">
                <div>
                  <div className="points-hero__bar-label">
                    <span>Tasks</span>
                    <span>
                      {Math.min(profile.tasksCompleted, nextCert.minTasks)} / {nextCert.minTasks}
                    </span>
                  </div>
                  <div className="progress-bar progress-bar--gold">
                    <span style={{ width: `${Math.min(100, (profile.tasksCompleted / nextCert.minTasks) * 100)}%` }} />
                  </div>
                </div>
                <div>
                  <div className="points-hero__bar-label">
                    <span>Points</span>
                    <span>
                      {Math.min(profile.points, nextCert.pointsCost)} / {nextCert.pointsCost}
                    </span>
                  </div>
                  <div className="progress-bar progress-bar--gold">
                    <span style={{ width: `${Math.min(100, (profile.points / nextCert.pointsCost) * 100)}%` }} />
                  </div>
                </div>
              </div>
              <p className="points-hero__next-note">
                {profile.tasksCompleted < nextCert.minTasks
                  ? `Complete ${nextCert.minTasks - profile.tasksCompleted} more task${nextCert.minTasks - profile.tasksCompleted === 1 ? '' : 's'} and keep ${Math.max(0, nextCert.pointsCost - profile.points)} points unspent to redeem it.`
                  : `Requirements met — redeem it below whenever you’re ready.`}
              </p>
            </>
          ) : (
            <>
              <span className="points-hero__next-kicker">
                <CheckCircle2 size={14} /> Every tier unlocked
              </span>
              <b>You’ve reached the top</b>
              <p className="points-hero__next-note">
                All certificate tiers meet your tasks and balance. Redeem any of them, or save your points for a later
                milestone.
              </p>
            </>
          )}
        </div>
      </section>

      <div className="points-grid">
        <div className="points-main">
          {/* ── Certificates to redeem ── */}
          <section>
            <div className="section-head">
              <div>
                <p className="eyebrow">Redeem your points</p>
                <h2 className="section-title">Certificates</h2>
              </div>
              <span className="section-head__aside">Signed digitally · PDF with a verification number</span>
            </div>
            <div className="cert-grid">
              {rewards.map((def, i) => {
                const tasksShort = Math.max(0, def.minTasks - profile.tasksCompleted);
                const pointsShort = Math.max(0, def.pointsCost - profile.points);
                const eligible = tasksShort === 0 && pointsShort === 0;
                return (
                  <article key={def.id} className={cn('cert-card', `cert-card--${i % 2 === 0 ? 'gold' : 'violet'}`, !eligible && 'is-locked')}>
                    <div className="cert-card__top">
                      <span className="cert-card__seal">
                        <Award size={22} />
                      </span>
                      <span className={cn('pill', eligible ? 'pill--emerald' : 'pill--neutral')}>
                        {eligible ? (
                          <>
                            <Check size={13} /> Ready to redeem
                          </>
                        ) : (
                          <>
                            <Lock size={13} /> Locked
                          </>
                        )}
                      </span>
                    </div>
                    <h3 className="cert-card__title">{def.title}</h3>
                    <p className="cert-card__sub">{def.subtitle}</p>
                    <p className="cert-card__desc">{def.description}</p>

                    <ul className="cert-card__reqs">
                      <li className={tasksShort === 0 ? 'is-met' : undefined}>
                        {tasksShort === 0 ? <CheckCircle2 size={15} /> : <Lock size={15} />}
                        <span>
                          {profile.tasksCompleted} of {def.minTasks} tasks confirmed
                          {tasksShort > 0 && <small>{tasksShort} more to go</small>}
                        </span>
                      </li>
                      <li className={pointsShort === 0 ? 'is-met' : undefined}>
                        {pointsShort === 0 ? <CheckCircle2 size={15} /> : <Lock size={15} />}
                        <span>
                          {def.pointsCost} points to redeem
                          {pointsShort > 0 && <small>You have {formatNumber(profile.points)} available</small>}
                        </span>
                      </li>
                    </ul>

                    <div className="cert-card__foot">
                      <div className="cert-card__cost">
                        <b>{def.pointsCost}</b>
                        <span>points</span>
                      </div>
                      <Button
                        variant={eligible ? 'primary' : 'secondary'}
                        disabled={!eligible}
                        leftIcon={eligible ? <Award size={16} /> : <Lock size={15} />}
                        onClick={() => openRedeem(def)}
                      >
                        {eligible ? 'Redeem' : tasksShort > 0 ? `${tasksShort} task${tasksShort === 1 ? '' : 's'} to go` : `Need ${pointsShort} more pts`}
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>

          {/* ── Issued certificates ── */}
          <section className="card">
            <div className="card__head">
              <div>
                <p className="eyebrow">Your wallet</p>
                <h2 className="card__title">Issued certificates</h2>
                <p className="card__sub">
                  Download the PDF any time. Each carries a unique number an institution can verify.
                </p>
              </div>
              <span className="pill pill--neutral">{volunteer.certificates.length} total</span>
            </div>

            {volunteer.certificates.length === 0 ? (
              <InlineNotice tone="neutral" icon={<Award size={17} />}>
                No certificates yet. Once you meet a tier’s requirements above, redeem it and it will be stored here.
              </InlineNotice>
            ) : (
              <ul className="issued-list">
                {volunteer.certificates.map((cert) => (
                  <li key={cert.id} className={cn('issued-card', cert.status === 'revoked' && 'is-revoked')}>
                    <span className={cn('issued-card__seal', cert.status === 'revoked' && 'is-revoked')}>
                      {cert.status === 'revoked' ? <AlertTriangle size={20} /> : <BadgeCheck size={20} />}
                    </span>
                    <div className="issued-card__copy">
                      <div className="issued-card__title-row">
                        <b>{cert.title}</b>
                        {cert.status === 'revoked' ? (
                          <span className="pill pill--coral">Revoked</span>
                        ) : (
                          <span className="pill pill--emerald">Valid</span>
                        )}
                      </div>
                      <span className="issued-card__sub">{cert.subtitle}</span>
                      <span className="issued-card__meta">
                        {cert.certificateNo} · Issued {formatDate(cert.issuedAt)} · {cert.pointsSpent} pts
                      </span>
                      {cert.status === 'revoked' && (
                        <span className="issued-card__revoked">
                          This certificate was revoked by the HelpX team. It can’t be downloaded or verified.
                        </span>
                      )}
                    </div>
                    <div className="issued-card__actions">
                      <Button variant="secondary" size="sm" leftIcon={<Eye size={15} />} onClick={() => setPreviewCert(cert)}>
                        View
                      </Button>
                      <Button
                        variant={cert.status === 'valid' ? 'primary' : 'ghost'}
                        size="sm"
                        disabled={cert.status === 'revoked'}
                        leftIcon={<Download size={15} />}
                        onClick={() => download(cert)}
                      >
                        PDF
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* ── Ledger ── */}
          <section className="card">
            <div className="card__head">
              <div>
                <p className="eyebrow">Points ledger</p>
                <h2 className="card__title">Every point, accounted for</h2>
                <p className="card__sub">Earned from confirmed tasks and feedback bonuses; spent on certificates.</p>
              </div>
              <div className="ledger-tabs" role="tablist" aria-label="Filter ledger">
                {(
                  [
                    ['all', 'All'],
                    ['earned', 'Earned'],
                    ['spent', 'Spent'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={ledgerFilter === key}
                    className={cn('ledger-tab', ledgerFilter === key && 'is-active')}
                    onClick={() => setLedgerFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            {ledger.length === 0 ? (
              <InlineNotice tone="neutral" icon={<Info size={17} />}>
                Nothing in this view yet. Try another filter.
              </InlineNotice>
            ) : (
              <ul className="ledger-list">
                {ledger.map((entry) => (
                  <LedgerRow key={entry.id} entry={entry} />
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* ── Side ── */}
        <aside className="points-side">
          <section className="card side-card">
            <div className="side-card__head">
              <h3 className="card__title">Badges</h3>
              <span className="pill pill--gold">
                {earnedBadges} / {volunteer.badges.length}
              </span>
            </div>
            <div className="badge-grid">
              {volunteer.badges.map((b) => {
                const Icon = BADGE_ICONS[b.icon] ?? Star;
                return (
                  <div key={b.id} className={cn('badge-tile', b.earned && 'is-earned')}>
                    <span className="badge-tile__icon">
                      <Icon size={18} />
                    </span>
                    <div>
                      <b>{b.title}</b>
                      <small>{b.earned ? (b.earnedAt ? `Earned ${formatDate(b.earnedAt)}` : 'Earned') : b.description}</small>
                    </div>
                    {b.earned ? (
                      <CheckCircle2 size={15} className="badge-tile__check" />
                    ) : (
                      <Lock size={14} className="badge-tile__lock" />
                    )}
                  </div>
                );
              })}
            </div>
            <p className="side-card__fine">
              <Info size={13} /> Badges are automatic. The next one unlocks as your confirmed task count grows.
            </p>
          </section>

          <section className="card side-card">
            <h3 className="card__title">How points work</h3>
            <ul className="check-list check-list--compact">
              <li>
                <HeartHandshake size={16} /> Each category has a base value — urgent requests add 5.
              </li>
              <li>
                <Star size={16} /> A 5-star rating adds a {settings.bonusFiveStars}-point bonus; 4 stars adds{' '}
                {settings.bonusFourStars}.
              </li>
              <li>
                <AlertTriangle size={16} /> Points are skipped if a safety concern is flagged on that task.
              </li>
              <li>
                <Award size={16} /> Redeeming a certificate immediately deducts its points from your balance.
              </li>
            </ul>
          </section>

          <section className="card side-card side-card--tip">
            <span className="side-card__tip-icon">
              <Sparkles size={17} />
            </span>
            <div>
              <b>Use them for good</b>
              <p>
                Certificates are a simple way to show colleges and employers the hours you gave. Keep tasks coming — the
                next tier is closer than it looks.
              </p>
            </div>
          </section>

          <Link to="/volunteer/home" className="card side-card side-card--link">
            <span className="side-card__tip-icon">
              <HeartHandshake size={17} />
            </span>
            <div>
              <b>Earn your next points</b>
              <p>There are neighbours nearby who could use a hand this week.</p>
            </div>
            <ArrowRight size={17} />
          </Link>
        </aside>
      </div>

      {/* ── Redeem modal ── */}
      <Modal
        open={Boolean(redeemTarget)}
        onClose={() => {
          if (!redeeming) setRedeemTarget(null);
        }}
        title={redeemTarget ? `Redeem “${redeemTarget.title}”?` : ''}
        eyebrow="Spend your points"
        size="sm"
        footer={
          <>
            <Button variant="ghost" disabled={redeeming} onClick={() => setRedeemTarget(null)}>
              Not yet
            </Button>
            <Button loading={redeeming} leftIcon={!redeeming ? <Award size={16} /> : undefined} onClick={confirmRedeem}>
              {redeeming ? 'Issuing…' : `Redeem for ${redeemTarget?.pointsCost ?? 0} pts`}
            </Button>
          </>
        }
      >
        {redeemTarget && (
          <div className="redeem-confirm">
            <div className="redeem-confirm__rows">
              <div>
                <span>Points available now</span>
                <b>{formatNumber(profile.points)} pts</b>
              </div>
              <div>
                <span>This certificate costs</span>
                <b>−{redeemTarget.pointsCost} pts</b>
              </div>
              <div className="is-total">
                <span>Balance after redeeming</span>
                <b>{formatNumber(profile.points - redeemTarget.pointsCost)} pts</b>
              </div>
            </div>
            <p className="modal-fine">
              <Info size={13} /> The certificate is issued in your name immediately, with a unique number and PDF
              download. Points spent are returned only if an admin revokes a certificate in error.
            </p>
            {redeemError && (
              <InlineNotice tone="danger" icon={<AlertTriangle size={17} />}>
                {redeemError}
              </InlineNotice>
            )}
          </div>
        )}
      </Modal>

      {/* ── Certificate preview modal ── */}
      <Modal
        open={Boolean(previewCert)}
        onClose={() => setPreviewCert(null)}
        title={issuedFlash ? 'Your certificate is ready' : 'Certificate'}
        eyebrow={previewCert ? previewCert.certificateNo : undefined}
        size="lg"
        footer={
          previewCert && (
            <>
              <Button variant="ghost" onClick={() => setPreviewCert(null)}>
                Close
              </Button>
              <Button
                leftIcon={<Download size={16} />}
                disabled={previewCert.status === 'revoked'}
                onClick={() => download(previewCert)}
              >
                Download PDF
              </Button>
            </>
          )
        }
      >
        {previewCert && (
          <div className="cert-preview">
            {previewCert.status === 'revoked' && (
              <InlineNotice tone="danger" icon={<AlertTriangle size={17} />} title="This certificate has been revoked">
                It remains in your wallet for your records but can’t be downloaded or used for verification.
              </InlineNotice>
            )}
            <CertificateArtwork cert={previewCert} />
            <p className="modal-fine">
              <BadgeCheck size={13} /> Issued to {previewCert.recipientName} on {formatDate(previewCert.issuedAt)}. The
              PDF version is generated in your browser from this record.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
