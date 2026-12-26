import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  BadgeCheck,
  Building2,
  CheckCircle2,
  Clock,
  FileCheck2,
  FileText,
  GraduationCap,
  IdCard,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  UserRound,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Button, Field, InlineNotice, Select } from '../../components/ui';
import { UploadBox } from '../../components/UploadBox';
import { cn, formatDate } from '../../lib/utils';
import type { VerificationStatus } from '../../types';

type Role = 'citizen' | 'volunteer';

const CITIZEN_DOC_TYPES = ['Aadhaar (masked)', 'Voter ID', 'Driving licence', 'Senior citizen card'];
const VOLUNTEER_DOC_TYPES = ['Aadhaar + live selfie', 'Aadhaar + centre confirmation', 'Passport + selfie'];
const STUDENT_DOC_TYPES = ['College ID + guardian consent', 'School ID + guardian consent'];

const MAX_FILES = 5;
const MAX_FILE_MB = 10;
const ACCEPT = 'image/jpeg,image/png,image/webp,application/pdf';

interface PickedFile {
  id: string;
  file: File;
  url?: string;
}

const STATUS_META: Record<
  VerificationStatus,
  { label: string; tone: 'neutral' | 'amber' | 'emerald' | 'rose'; icon: typeof CheckCircle2 }
> = {
  not_started: { label: 'Not started', tone: 'neutral', icon: Clock },
  draft: { label: 'Draft · not submitted', tone: 'amber', icon: FileText },
  pending: { label: 'Pending review', tone: 'amber', icon: Clock },
  resubmission_requested: { label: 'Resubmission requested', tone: 'rose', icon: RefreshCw },
  approved: { label: 'Verified', tone: 'emerald', icon: CheckCircle2 },
  rejected: { label: 'Needs attention', tone: 'rose', icon: AlertCircle },
  revoked: { label: 'Revoked', tone: 'rose', icon: AlertCircle },
  expired: { label: 'Expired', tone: 'amber', icon: Clock },
};

function StatusPill({ status }: { status: VerificationStatus }) {
  const m = STATUS_META[status] ?? STATUS_META.not_started;
  const Icon = m.icon;
  return (
    <span className={cn('pill', `pill--${m.tone}`, 'pill--lg')}>
      <Icon size={15} /> {m.label}
    </span>
  );
}

function canApply(status: VerificationStatus): boolean {
  return (
    status === 'not_started' ||
    status === 'draft' ||
    status === 'rejected' ||
    status === 'resubmission_requested' ||
    status === 'revoked' ||
    status === 'expired'
  );
}

function humanSize(bytes?: number | null): string {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function VerificationPage({ role }: { role: Role }) {
  const isCitizen = role === 'citizen';
  const pushToast = useToastStore((s) => s.push);
  const citizen = useAppStore((s) => s.citizen);
  const volunteer = useAppStore((s) => s.volunteer);
  const institutions = useAppStore((s) => s.institutions);
  const submitMyVerification = useAppStore((s) => s.submitMyVerification);

  const info = isCitizen ? citizen.verification : volunteer.verification;
  const status = info.status;
  const profile = isCitizen ? citizen.profile : volunteer.profile;
  const accountType = volunteer.profile.accountType;
  const isMinor = Boolean(volunteer.profile.isMinor);

  const documentTypes = isCitizen
    ? CITIZEN_DOC_TYPES
    : accountType === 'student'
      ? STUDENT_DOC_TYPES
      : VOLUNTEER_DOC_TYPES;

  // Inferred verification centre / institution from the applicant's own profile where known.
  const institutionName = useMemo(() => {
    if (isCitizen) return undefined;
    const id = volunteer.profile.institutionId;
    if (id) return institutions.find((i) => i.id === id)?.name;
    return undefined;
  }, [isCitizen, institutions, volunteer.profile.institutionId]);

  const [docType, setDocType] = useState<string>(info.documentType || documentTypes[0]);
  const [picked, setPicked] = useState<PickedFile[]>([]);
  const [guardianContact, setGuardianContact] = useState(info.guardianContact || '');
  const [consent, setConsent] = useState(Boolean(info.guardianConsent));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Keep the selected type valid if the applicant switches between volunteer kinds.
  const docTypeValue = documentTypes.includes(docType) ? docType : documentTypes[0];

  const existingDocs = info.documents ?? [];
  const remainingSlots = Math.max(0, MAX_FILES - (status === 'draft' ? existingDocs.length : 0));

  const addFiles = (files: File[]) => {
    setError(null);
    const room = Math.max(0, Math.min(remainingSlots, MAX_FILES) - picked.length);
    if (room <= 0) {
      setError(`You can upload up to ${MAX_FILES} documents per application.`);
      return;
    }
    const accepted: PickedFile[] = files.slice(0, room).map((file) => ({
      id: `${file.name}-${file.size}-${Math.random().toString(36).slice(2, 8)}`,
      file,
      url: file.type.startsWith('image/') ? URL.createObjectURL(file) : undefined,
    }));
    setPicked((p) => [...p, ...accepted].slice(0, Math.max(0, remainingSlots)));
  };

  const removePicked = (id: string) => {
    setPicked((p) => {
      const target = p.find((x) => x.id === id);
      if (target?.url) URL.revokeObjectURL(target.url);
      return p.filter((x) => x.id !== id);
    });
  };

  const submit = async () => {
    setError(null);
    if (picked.length === 0 && !(status === 'draft' && existingDocs.length > 0)) {
      setError('Choose at least one clear photo or PDF of your document before submitting.');
      return;
    }
    if (!isCitizen && accountType === 'student' && isMinor) {
      if (!consent) {
        setError('A parent or guardian must tick consent before you submit.');
        return;
      }
      if (guardianContact.trim().length < 6) {
        setError('Add your parent or guardian’s name and contact number.');
        return;
      }
    }
    setBusy(true);
    const res = await submitMyVerification({
      documentType: docTypeValue,
      files: picked.map((p) => p.file),
      guardianConsent: !isCitizen && accountType === 'student' && isMinor ? true : undefined,
      guardianContact: !isCitizen && accountType === 'student' && isMinor ? guardianContact.trim() : undefined,
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    for (const p of picked) if (p.url) URL.revokeObjectURL(p.url);
    setPicked([]);
    pushToast('Submitted for review. An admin reviewer will check it shortly.', 'success');
  };

  const infoFacts = isCitizen
    ? [
        { label: 'Full name', value: citizen.profile.name || '—' },
        { label: 'Email', value: citizen.profile.email || '—' },
        { label: 'Mobile', value: citizen.profile.phone || 'Not added' },
        { label: 'Neighbourhood', value: citizen.profile.area || '—' },
      ]
    : [
        { label: 'Full name', value: volunteer.profile.name || '—' },
        { label: 'Account type', value: accountType === 'student' ? 'Student volunteer' : 'Adult volunteer' },
        { label: 'Institution', value: institutionName || 'Not affiliated' },
        { label: 'Neighbourhood', value: volunteer.profile.city || '—' },
        { label: 'Volunteer code', value: volunteer.profile.volunteerCode || 'Issued after approval' },
      ];

  const showForm = canApply(status);

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Trust &amp; safety</p>
          <h1 className="page-title">{isCitizen ? 'Your verification' : 'Volunteer verification'}</h1>
          <p className="page-lede">
            {isCitizen
              ? 'One-time identity check so neighbours know everyone on HelpX is real. Your documents are never shown to volunteers.'
              : accountType === 'student'
                ? 'Student volunteers are verified with their college or school ID, with guardian consent for under-18s, for everyday requests only.'
                : 'Adult volunteers are verified with a photo ID before they can see nearby requests or receive SOS alerts.'}
          </p>
        </div>
        <StatusPill status={status} />
      </header>

      <div className="verify-grid">
        <div className="verify-main">
          {status === 'approved' && (
            <>
              <section className="card card--verified">
                <div className="verified-hero">
                  <span className="verified-hero__seal">
                    <BadgeCheck size={34} strokeWidth={1.7} />
                  </span>
                  <div>
                    <p className="eyebrow">You’re all set</p>
                    <h2>{isCitizen ? 'Your identity is verified' : 'You’re a verified volunteer'}</h2>
                    <p>
                      {isCitizen
                        ? 'You can post requests and raise an SOS whenever you need. Volunteers only ever see your first name and approximate area before you confirm them.'
                        : 'You can go available, see nearby requests and — for adult volunteers who opt in — receive SOS alerts. Citizens see your verified badge when you express interest.'}
                    </p>
                  </div>
                </div>
                <dl className="fact-grid">
                  <div className="fact">
                    <dt>{isCitizen ? 'Account' : 'Volunteer ID'}</dt>
                    <dd className="mono">
                      {isCitizen
                        ? info.code || (info.id ? `…${info.id.slice(-6)}` : 'Verified')
                        : volunteer.profile.volunteerCode || info.code || '—'}
                    </dd>
                  </div>
                  <div className="fact">
                    <dt>Verified on</dt>
                    <dd>{info.verifiedOn ? formatDate(info.verifiedOn) : '—'}</dd>
                  </div>
                  <div className="fact">
                    <dt>Document used</dt>
                    <dd>{info.documentType ?? '—'}</dd>
                  </div>
                  <div className="fact">
                    <dt>Expires</dt>
                    <dd>{info.expiresAt ? formatDate(info.expiresAt) : 'No expiry set'}</dd>
                  </div>
                </dl>
                <div className="card__actions">
                  {isCitizen ? (
                    <Link to="/citizen/home" className="btn btn--primary btn--md">
                      <span className="btn__label">Go to home</span>
                      <span className="btn__icon btn__icon--right">
                        <ArrowRight size={16} />
                      </span>
                    </Link>
                  ) : (
                    <Link to="/volunteer/home" className="btn btn--primary btn--md">
                      <span className="btn__label">Find nearby requests</span>
                      <span className="btn__icon btn__icon--right">
                        <ArrowRight size={16} />
                      </span>
                    </Link>
                  )}
                </div>
              </section>

              <section className="card">
                <header className="card__head">
                  <div>
                    <h2 className="card__title">What verification unlocks</h2>
                    <p className="card__sub">Permissions attached to your verified account.</p>
                  </div>
                </header>
                <ul className="check-list">
                  {(isCitizen
                    ? [
                        'Post help requests to verified volunteers nearby',
                        'See interested volunteers, their skills and ratings, then choose',
                        'Raise an SOS that alerts opted-in adult volunteers and shows a one-tap call to 112',
                        'Add trusted contacts who are listed on your emergency card',
                      ]
                    : accountType === 'student'
                      ? [
                          'See nearby everyday requests within your service radius',
                          'Express interest — the citizen always confirms before details are shared',
                          'Earn points for completed tasks and redeem them for certificates',
                          'Complete tasks with a completion photo or a short note',
                        ]
                      : [
                          'See nearby requests and express interest when your skills fit',
                          'Opt in to receive SOS alerts from neighbours near you (SOS is never sent to student accounts)',
                          'Earn points for completed tasks and redeem them for certificates',
                          'Your verified volunteer code is shown on offers and certificates',
                        ]).map((line) => (
                    <li key={line}>
                      <CheckCircle2 size={17} /> {line}
                    </li>
                  ))}
                </ul>
                {isCitizen && (
                  <InlineNotice tone="neutral" icon={<ShieldCheck size={17} />} title="What we store">
                    Uploaded identity documents are kept only for admin review and are never shown to volunteers. You
                    can request account deletion from Profile &amp; settings.
                  </InlineNotice>
                )}
              </section>
            </>
          )}

          {status === 'pending' && (
            <section className="card card--pending">
              <div className="pending-hero">
                <span className="pending-hero__seal">
                  <Clock size={32} strokeWidth={1.8} />
                </span>
                <div>
                  <p className="eyebrow">In the review queue</p>
                  <h2>Your application is with a reviewer</h2>
                  <p>
                    Submitted {info.submittedAt ? formatDate(info.submittedAt) : 'just now'}. An admin will check your
                    documents. We’ll notify you here as soon as there is a decision — you don’t need to do anything
                    else.
                  </p>
                </div>
              </div>
              <dl className="fact-grid">
                <div className="fact">
                  <dt>Document type</dt>
                  <dd>{info.documentType ?? '—'}</dd>
                </div>
                <div className="fact">
                  <dt>Status</dt>
                  <dd>
                    <span className="pill pill--amber">
                      <span className="live-dot live-dot--amber" /> In review queue
                    </span>
                  </dd>
                </div>
                <div className="fact">
                  <dt>Submitted</dt>
                  <dd>{info.submittedAt ? formatDate(info.submittedAt) : 'Just now'}</dd>
                </div>
                <div className="fact">
                  <dt>Documents uploaded</dt>
                  <dd>{existingDocs.length || '—'}</dd>
                </div>
              </dl>
              {existingDocs.length > 0 && (
                <ul className="doc-list" style={{ listStyle: 'none', padding: 0, margin: '12px 0 0', display: 'grid', gap: 8 }}>
                  {existingDocs.map((d) => (
                    <li key={d.id} style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 14 }}>
                      <FileCheck2 size={16} />
                      <span>{d.fileName || d.documentType}</span>
                      {d.sizeBytes ? <span style={{ opacity: 0.6 }}>· {humanSize(d.sizeBytes)}</span> : null}
                    </li>
                  ))}
                </ul>
              )}
              <div className="queue-steps">
                <div className="queue-step is-done">
                  <span>1</span>
                  <div>
                    <b>Documents received</b>
                    <small>Visible only to admin reviewers</small>
                  </div>
                </div>
                <div className="queue-step is-current">
                  <span>2</span>
                  <div>
                    <b>Manual review</b>
                    <small>An admin checks the documents against your profile</small>
                  </div>
                </div>
                <div className="queue-step">
                  <span>3</span>
                  <div>
                    <b>{isCitizen ? 'Citizen account activated' : 'Volunteer ID issued'}</b>
                    <small>{isCitizen ? 'You can start requesting help' : 'You can go available for requests'}</small>
                  </div>
                </div>
              </div>
              <InlineNotice tone="info" icon={<Sparkles size={17} />} title="Need a decision quickly?">
                Reviews are done by HelpX admins from the{' '}
                <Link to="/admin/verifications" className="text-link">
                  Admin verification queue
                </Link>
                . Updates sync back here automatically when the decision is made.
              </InlineNotice>
            </section>
          )}

          {status === 'rejected' && (
            <section className="card card--rejected">
              <div className="pending-hero pending-hero--rose">
                <span className="pending-hero__seal">
                  <AlertCircle size={32} strokeWidth={1.8} />
                </span>
                <div>
                  <p className="eyebrow">Action needed</p>
                  <h2>Your verification wasn’t approved</h2>
                  <p>{info.rejectionReason || 'The reviewer could not confirm your documents. Please upload a clearer copy and try again.'}</p>
                </div>
              </div>
              {info.rejectionReason && (
                <InlineNotice tone="warning" icon={<AlertCircle size={17} />} title="Reviewer’s note">
                  {info.rejectionReason}
                </InlineNotice>
              )}
            </section>
          )}

          {status === 'resubmission_requested' && (
            <section className="card card--rejected">
              <div className="pending-hero pending-hero--rose">
                <span className="pending-hero__seal">
                  <RefreshCw size={30} strokeWidth={1.8} />
                </span>
                <div>
                  <p className="eyebrow">Action needed</p>
                  <h2>The reviewer asked for another copy</h2>
                  <p>{info.rejectionReason || 'Please replace or add a clearer document and submit again.'}</p>
                </div>
              </div>
              {info.rejectionReason && (
                <InlineNotice tone="warning" icon={<AlertCircle size={17} />} title="Reviewer’s note">
                  {info.rejectionReason}
                </InlineNotice>
              )}
            </section>
          )}

          {(status === 'revoked' || status === 'expired') && (
            <section className="card card--rejected">
              <div className="pending-hero pending-hero--rose">
                <span className="pending-hero__seal">
                  <AlertCircle size={30} strokeWidth={1.8} />
                </span>
                <div>
                  <p className="eyebrow">{status === 'revoked' ? 'Verification revoked' : 'Verification expired'}</p>
                  <h2>{status === 'revoked' ? 'Your verification was revoked by an admin' : 'Your verification has expired'}</h2>
                  <p>
                    {info.rejectionReason ||
                      (status === 'revoked'
                        ? 'An administrator revoked your verification. You can submit a fresh application below or contact support.'
                        : 'Your verified status lapsed. Submit a fresh application below to renew it.')}
                  </p>
                </div>
              </div>
            </section>
          )}

          {showForm && (
            <section className="card">
              <header className="card__head">
                <div>
                  <p className="eyebrow">
                    {status === 'draft'
                      ? 'Continue your application'
                      : status === 'resubmission_requested' || status === 'rejected'
                        ? 'Try again'
                        : 'One-time check'}
                  </p>
                  <h2 className="card__title">
                    {isCitizen
                      ? 'Verify your identity'
                      : accountType === 'student'
                        ? 'Verify as a student'
                        : 'Verify as an adult volunteer'}
                  </h2>
                  <p className="card__sub">
                    {isCitizen
                      ? 'Choose the document you are uploading and add a clear photo or PDF. An admin reviews it, usually within a few hours.'
                      : accountType === 'student'
                        ? 'Upload your college or school ID. If you are under 18, a parent or guardian must also give consent below. Student accounts help with everyday requests only.'
                        : 'Choose your ID document type and upload a clear photo or PDF. An admin reviews it before your account is activated.'}
                  </p>
                </div>
              </header>

              {status === 'draft' && existingDocs.length > 0 && (
                <InlineNotice tone="info" icon={<FileCheck2 size={17} />} title="Already uploaded">
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 4 }}>
                    {existingDocs.map((d) => (
                      <li key={d.id}>
                        {d.fileName || d.documentType} {d.sizeBytes ? `· ${humanSize(d.sizeBytes)}` : ''}
                      </li>
                    ))}
                  </ul>
                  Add any remaining documents below and submit for review.
                </InlineNotice>
              )}

              <div className="form-grid form-grid--2">
                <Field
                  label={
                    isCitizen
                      ? 'Identity document'
                      : accountType === 'student'
                        ? 'Student ID document'
                        : 'ID document type'
                  }
                >
                  <Select value={docTypeValue} onChange={(e) => setDocType(e.target.value)}>
                    {documentTypes.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Account" hint="Taken from the profile you registered with.">
                  <div className="input" style={{ display: 'flex', alignItems: 'center', background: 'var(--paper-2, #f4f0e8)' }}>
                    {isCitizen
                      ? `Citizen · ${citizen.profile.email || citizen.profile.phone || 'registered account'}`
                      : `${accountType === 'student' ? 'Student volunteer' : 'Adult volunteer'}${isMinor ? ' (under 18)' : ''} · ${volunteer.profile.email || 'registered account'}`}
                  </div>
                </Field>
              </div>

              <div className="upload-block">
                <span className="field__label">
                  {isCitizen
                    ? 'Upload your ID document'
                    : accountType === 'student'
                      ? 'Upload your college or school ID'
                      : 'Upload your photo ID'}
                </span>
                <UploadBox
                  title="Drag files here or browse"
                  hint={`JPG, PNG, WebP or PDF · up to ${MAX_FILE_MB} MB each · up to ${Math.max(1, remainingSlots)} file${remainingSlots === 1 ? '' : 's'}`}
                  accept={ACCEPT}
                  multiple
                  maxFiles={Math.max(1, remainingSlots)}
                  maxSizeMb={MAX_FILE_MB}
                  previews={picked.map((p) => ({ id: p.id, name: p.file.name, url: p.url }))}
                  onFiles={addFiles}
                  onRemove={removePicked}
                />
                <p className="upload-block__note">
                  <ShieldCheck size={14} /> Documents are only visible to admin reviewers — never to citizens or
                  volunteers. Mask Aadhaar numbers before uploading.
                </p>
              </div>

              {!isCitizen && accountType === 'student' && isMinor && (
                <div className="guardian-box">
                  <div className="guardian-box__head">
                    <span className="guardian-box__icon">
                      <GraduationCap size={19} />
                    </span>
                    <div>
                      <b>Guardian consent</b>
                      <p>Required because you are under 18. Emergency (SOS) alerts are disabled for student accounts.</p>
                    </div>
                  </div>
                  <div className="form-grid form-grid--2">
                    <Field label="Parent or guardian’s name and contact" htmlFor="guardian-contact">
                      <input
                        id="guardian-contact"
                        className="input"
                        placeholder="e.g. Sunita Mehta · +919810000000"
                        value={guardianContact}
                        onChange={(e) => setGuardianContact(e.target.value)}
                      />
                    </Field>
                  </div>
                  <label className="checkbox-row">
                    <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                    <span>My parent or guardian consents to me volunteering for everyday requests only (no SOS alerts).</span>
                  </label>
                </div>
              )}

              {!isCitizen && accountType === 'student' && !isMinor && (
                <InlineNotice tone="neutral" icon={<GraduationCap size={17} />}>
                  As a student volunteer you can help with everyday requests. Student accounts never receive SOS alerts.
                </InlineNotice>
              )}

              {error && (
                <InlineNotice tone="danger" icon={<AlertCircle size={17} />}>
                  {error}
                </InlineNotice>
              )}

              <div className="card__actions">
                <Button size="lg" loading={busy} leftIcon={<UploadCloud size={17} />} onClick={() => void submit()}>
                  Submit for review
                </Button>
              </div>
            </section>
          )}
        </div>

        <aside className="verify-side">
          <section className="card card--tinted">
            <h3 className="card__title">Your details</h3>
            <dl className="side-facts">
              {infoFacts.map((f) => (
                <div key={f.label}>
                  <dt>{f.label}</dt>
                  <dd>{f.value}</dd>
                </div>
              ))}
            </dl>
            {isCitizen && (
              <Link to="/citizen/profile" className="text-link">
                Edit details <ArrowRight size={14} />
              </Link>
            )}
            {!isCitizen && (
              <Link to="/volunteer/profile" className="text-link">
                Edit details <ArrowRight size={14} />
              </Link>
            )}
          </section>

          <section className="card verify-tips">
            <h3 className="card__title">A clear photo means a faster check</h3>
            <ul className="tip-list">
              <li>
                <IdCard size={17} />
                <span>Place the ID on a flat, dark surface in good light.</span>
              </li>
              <li>
                <Building2 size={17} />
                <span>Include all four corners — don’t crop the edges.</span>
              </li>
              <li>
                <ShieldCheck size={17} />
                <span>For Aadhaar, mask the first 8 digits before uploading.</span>
              </li>
              <li>
                <UserRound size={17} />
                <span>Photos should be sharp, straight-on and glare-free. PDFs are accepted too.</span>
              </li>
            </ul>
          </section>

          <section className="card">
            <h3 className="card__title">What keeps your data safe</h3>
            <p className="card__sub">
              Documents are stored on the HelpX server, visible only to admin reviewers, and never shared with other
              users. You can request account deletion from your profile settings.
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}

export function CitizenVerification() {
  return <VerificationPage role="citizen" />;
}

export function VolunteerVerification() {
  return <VerificationPage role="volunteer" />;
}
