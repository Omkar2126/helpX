import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Award,
  BadgeCheck,
  BellRing,
  Check,
  CheckCircle2,
  Download,
  FileBadge2,
  GraduationCap,
  HeartHandshake,
  Info,
  LogOut,
  MapPin,
  Pencil,
  Phone,
  Plus,
  Save,
  ShieldCheck,
  Siren,
  Sparkles,
  Star,
  Trash2,
  UserRound,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { LANGUAGES, QUALIFICATION_TYPES, SKILL_CATALOG, languageLabel, skillLabel } from '../../data/catalog';
import { Avatar, Button, Field, InlineNotice, Input, Modal, Segmented, Select, Textarea, Toggle } from '../../components/ui';
import { cn, formatDate } from '../../lib/utils';
import type { Qualification } from '../../types';

type Tab = 'details' | 'skills' | 'safety' | 'account';

const QUAL_STATUS: Record<Qualification['status'], { label: string; pill: string }> = {
  pending: { label: 'Awaiting check', pill: 'pill--amber' },
  approved: { label: 'Verified', pill: 'pill--emerald' },
  rejected: { label: 'Not approved', pill: 'pill--coral' },
  expired: { label: 'Expired', pill: 'pill--neutral' },
  revoked: { label: 'Revoked', pill: 'pill--neutral' },
};

export function VolunteerProfile() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const volunteer = useAppStore((s) => s.volunteer);
  const requests = useAppStore((s) => s.requests);
  const settings = useAppStore((s) => s.settings);
  const updateProfile = useAppStore((s) => s.updateVolunteerProfile);
  const toggleAvailability = useAppStore((s) => s.toggleAvailability);
  const addQualification = useAppStore((s) => s.addQualification);
  const signOut = useAppStore((s) => s.signOutVolunteer);
  const requestDeletion = useAppStore((s) => s.requestAccountDeletion);

  const p = volunteer.profile;
  const isStudent = p.accountType === 'student';
  const isMinor = Boolean(p.isMinor);
  const approved = volunteer.verification.status === 'approved';
  const languagesKey = p.languages.slice().sort().join(',');
  const skillsKey = p.skills.slice().sort().join(',');

  const [tab, setTab] = useState<Tab>('details');

  // Details form (name lives on the account; city and languages on the volunteer profile)
  const [name, setName] = useState(p.name);
  const [city, setCity] = useState(p.area);
  const [languages, setLanguages] = useState<string[]>(p.languages);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [savingDetails, setSavingDetails] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);

  // Skills + radius form
  const [skills, setSkills] = useState<string[]>(p.skills);
  const [radius, setRadius] = useState(Math.min(25, Math.max(1, Math.round(p.serviceRadiusKm))));
  const [savingSkills, setSavingSkills] = useState(false);
  const [skillsFlash, setSkillsFlash] = useState(false);

  // Qualification form
  const [qualType, setQualType] = useState(QUALIFICATION_TYPES[0]?.code ?? 'first_aid');
  const [qualTitle, setQualTitle] = useState('');
  const [qualIssuer, setQualIssuer] = useState('');
  const [qualError, setQualError] = useState<string | null>(null);
  const [savingQual, setSavingQual] = useState(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);

  useEffect(() => {
    setName(p.name);
    setCity(p.area);
    setLanguages(p.languages);
  }, [p.name, p.area, languagesKey]);

  useEffect(() => {
    setSkills(p.skills);
    setRadius(Math.min(25, Math.max(1, Math.round(p.serviceRadiusKm))));
  }, [skillsKey, p.serviceRadiusKm, p.skills]);

  const history = useMemo(
    () =>
      requests
        .filter((r) => r.source === 'task' && r.volunteerId === p.id && r.status === 'completed')
        .sort((a, b) => new Date(b.completedAt ?? b.createdAt).getTime() - new Date(a.completedAt ?? a.createdAt).getTime()),
    [requests, p.id],
  );

  const detailsDirty =
    name.trim() !== p.name ||
    city.trim() !== (p.area || '') ||
    languages.slice().sort().join(',') !== languagesKey;
  const skillsDirty = skills.slice().sort().join(',') !== skillsKey || radius !== p.serviceRadiusKm;

  const toggleLanguage = (code: string) => {
    setLanguages((cur) => (cur.includes(code) ? cur.filter((l) => l !== code) : [...cur, code]));
  };

  const toggleSkill = (code: string) => {
    setSkills((cur) => (cur.includes(code) ? cur.filter((s) => s !== code) : [...cur, code]));
  };

  const saveDetails = async () => {
    if (name.trim().length < 2) {
      setProfileError('Please enter your full name.');
      return;
    }
    if (city.trim().length < 2) {
      setProfileError('Add the city you volunteer in.');
      return;
    }
    if (languages.length === 0) {
      setProfileError('Pick at least one language you can help in.');
      return;
    }
    setProfileError(null);
    setSavingDetails(true);
    const res = await updateProfile({ name: name.trim(), city: city.trim(), languages: [...languages] });
    setSavingDetails(false);
    if (!res.ok) {
      setProfileError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    setSavedFlash(true);
    window.setTimeout(() => setSavedFlash(false), 2200);
    pushToast('Profile updated.', 'success');
  };

  const saveSkills = async () => {
    if (skills.length === 0) {
      pushToast('Keep at least one skill selected.', 'error');
      return;
    }
    setSavingSkills(true);
    const res = await updateProfile({ skills, serviceRadiusKm: radius });
    setSavingSkills(false);
    if (!res.ok) {
      pushToast(res.error, 'error');
      return;
    }
    setSkillsFlash(true);
    window.setTimeout(() => setSkillsFlash(false), 2200);
    pushToast('Skills and service radius saved. Matching uses them right away.', 'success');
  };

  const submitQualification = async () => {
    if (qualTitle.trim().length < 3) {
      setQualError('Add the qualification or training title.');
      return;
    }
    setQualError(null);
    setSavingQual(true);
    const res = await addQualification(qualTitle.trim(), qualIssuer.trim(), qualType);
    setSavingQual(false);
    if (!res.ok) {
      setQualError(res.error);
      pushToast(res.error, 'error');
      return;
    }
    setQualTitle('');
    setQualIssuer('');
    pushToast('Qualification submitted for review.', 'success');
  };

  const downloadMyData = () => {
    const data = {
      exportedAt: new Date().toISOString(),
      note: 'HelpX volunteer account data from this signed-in session.',
      profile: p,
      verification: volunteer.verification,
      ledger: volunteer.ledger,
      badges: volunteer.badges,
      certificates: volunteer.certificates,
      completedTasks: history.map((r) => ({ id: r.id, title: r.title, completedAt: r.completedAt ?? null })),
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `helpx-${p.volunteerCode || 'volunteer'}-data-export.json`;
    a.click();
    URL.revokeObjectURL(url);
    pushToast('Data export downloaded.', 'success');
  };

  const verificationLabel = approved
    ? `Verified · ${p.volunteerCode}`
    : volunteer.verification.status === 'pending'
      ? 'Verification pending'
      : volunteer.verification.status === 'resubmission_requested'
        ? 'Verification needs resubmission'
        : volunteer.verification.status === 'rejected'
          ? 'Verification not approved'
          : volunteer.verification.status === 'revoked'
            ? 'Verification revoked'
            : volunteer.verification.status === 'expired'
              ? 'Verification expired'
              : volunteer.verification.status === 'draft'
                ? 'Verification draft'
                : 'Not verified yet';

  return (
    <div className="page-stack vol-profile">
      <header className="page-head">
        <div>
          <p className="eyebrow">Volunteer account</p>
          <h1 className="page-title">Profile &amp; preferences</h1>
          <p className="page-lede">
            What citizens see before they confirm you, the skills you offer, how far you’ll travel and how alerts reach
            you.
          </p>
        </div>
        <span className={cn('pill', approved ? 'pill--emerald' : 'pill--amber', 'pill--lg')}>
          {approved ? <BadgeCheck size={15} /> : <AlertTriangle size={15} />}
          {verificationLabel}
        </span>
      </header>

      {/* Hero */}
      <section className="profile-hero">
        <div className="profile-hero__main">
          <Avatar name={p.name} color="#14634E" size="xl" />
          <div>
            <h2>{p.name}</h2>
            <p className="profile-hero__meta">
              <span>
                <Phone size={14} /> {p.phone || 'No phone on file'}
              </span>
              <span>
                <MapPin size={14} /> {p.area || 'City not set'}
              </span>
              <span>
                <HeartHandshake size={14} /> With HelpX since {formatDate(p.joinedAt)}
              </span>
            </p>
            <div className="profile-hero__pills">
              <span className="pill pill--gold">
                <Star size={13} fill="currentColor" /> {p.rating} rating
              </span>
              <span className="pill pill--neutral">
                {isStudent ? <GraduationCap size={13} /> : <UserRound size={13} />}
                {isStudent ? 'Student volunteer' : 'Adult volunteer'}
              </span>
              <span className={cn('pill', p.available ? 'pill--emerald' : 'pill--neutral')}>
                <span className={cn('live-dot', p.available ? 'live-dot--emerald' : 'live-dot--muted')} />
                {p.available ? 'Available' : 'Off duty'}
              </span>
            </div>
          </div>
        </div>
        <div className="profile-hero__stats">
          <div>
            <b>{p.tasksCompleted}</b>
            <span>tasks done</span>
          </div>
          <div>
            <b>{p.points}</b>
            <span>points</span>
          </div>
          <div>
            <b>{p.skills.length}</b>
            <span>skills offered</span>
          </div>
        </div>
      </section>

      <Segmented<Tab>
        ariaLabel="Profile sections"
        value={tab}
        onChange={setTab}
        options={[
          { value: 'details', label: 'Profile' },
          { value: 'skills', label: 'Skills & radius' },
          { value: 'safety', label: 'Availability & alerts' },
          { value: 'account', label: 'Account' },
        ]}
      />

      {/* ── Details ── */}
      {tab === 'details' && (
        <div className="profile-grid">
          <section className="card">
            <div className="card__head">
              <div>
                <p className="eyebrow">About you</p>
                <h2 className="card__title">Personal details</h2>
                <p className="card__sub">
                  Before a citizen confirms you, they only see your first name and last initial, your skills, rating and
                  any note you send with an offer.
                </p>
              </div>
              {savedFlash && (
                <span className="pill pill--emerald">
                  <CheckCircle2 size={13} /> Saved
                </span>
              )}
            </div>

            <div className="form-grid">
              <Field label="Full name" htmlFor="vp-name" hint="Shown in full to a citizen only after they confirm you.">
                <Input id="vp-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
              </Field>
              <Field label="City" htmlFor="vp-city" hint="Used for your volunteer record and nearby feed. Your exact address is never shown.">
                <Input
                  id="vp-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  maxLength={80}
                  placeholder="e.g. New Delhi"
                />
              </Field>
              <Field label="Email" htmlFor="vp-email" hint="Email on your account. Contact HelpX support to change it.">
                <Input id="vp-email" value={p.email || 'No email on file'} readOnly disabled />
              </Field>
              <Field label="Phone number" htmlFor="vp-phone" hint="Phone on your account. Contact HelpX support to change it.">
                <Input id="vp-phone" value={p.phone || 'No phone on file'} readOnly disabled />
              </Field>
            </div>

            <Field label="Languages you can help in" hint="Pick every language you’re comfortable using with a neighbour.">
              <div className="chip-picker">
                {LANGUAGES.map((lang) => {
                  const active = languages.includes(lang.code);
                  return (
                    <button
                      key={lang.code}
                      type="button"
                      aria-pressed={active}
                      className={cn('pick-chip', active && 'is-active')}
                      onClick={() => toggleLanguage(lang.code)}
                    >
                      {active && <Check size={13} strokeWidth={3} />}
                      {lang.label}
                    </button>
                  );
                })}
              </div>
            </Field>

            {profileError && (
              <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
                {profileError}
              </InlineNotice>
            )}

            <div className="card__actions">
              <Button
                leftIcon={!savingDetails ? <Save size={16} /> : undefined}
                loading={savingDetails}
                disabled={!detailsDirty || savingDetails}
                onClick={() => void saveDetails()}
              >
                Save changes
              </Button>
              <Button
                variant="ghost"
                disabled={!detailsDirty || savingDetails}
                onClick={() => {
                  setName(p.name);
                  setCity(p.area);
                  setLanguages(p.languages);
                  setProfileError(null);
                }}
              >
                Discard
              </Button>
            </div>
          </section>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <h3 className="card__title">What citizens see</h3>
              <div className="mini-profile">
                <Avatar name={p.name} color="#14634E" size="md" />
                <div>
                  <b>
                    {p.name.split(' ')[0]} {p.name.split(' ').length > 1 ? `${p.name.split(' ').slice(-1)[0][0]}.` : ''}
                  </b>
                  <small>
                    <BadgeCheck size={13} /> {approved ? 'Verified volunteer' : 'Verification not yet approved'}
                  </small>
                </div>
              </div>
              <div className="mini-profile__stats">
                <span>
                  <Star size={13} fill="currentColor" /> {p.rating} rating
                </span>
                <span>{p.tasksCompleted} tasks done</span>
                <span>{isStudent ? 'Student' : 'Adult'}</span>
              </div>
              <div className="tag-wrap">
                {p.skills.slice(0, 5).map((s) => (
                  <span key={s} className="skill-chip">
                    {skillLabel(s)}
                  </span>
                ))}
              </div>
              <p className="side-card__fine">
                <ShieldCheck size={13} /> Citizens only see your first name and last initial before confirming you. Phone
                numbers are never shared between citizens and volunteers.
              </p>
            </section>

            <section className="card side-card">
              <h3 className="card__title">Verification</h3>
              <ul className="check-list check-list--compact">
                <li>
                  <BadgeCheck size={16} /> Volunteer ID {p.volunteerCode}
                </li>
                {volunteer.verification.institution && (
                  <li>
                    <ShieldCheck size={16} /> {volunteer.verification.institution}
                  </li>
                )}
                {volunteer.verification.documentType && (
                  <li>
                    <FileBadge2 size={16} /> Document on file: {volunteer.verification.documentType.replace(/_/g, ' ')}
                  </li>
                )}
              </ul>
              <Link to="/volunteer/verification" className="btn btn--secondary btn--sm btn--block">
                <span className="btn__label">View verification status</span>
              </Link>
            </section>

            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <UserRound size={17} />
              </span>
              <div>
                <b>A note on ages</b>
                <p>
                  We never show your age to citizens — only whether you’re an adult or student volunteer. It’s not needed
                  to decide who can help.
                </p>
              </div>
            </section>
          </aside>
        </div>
      )}

      {/* ── Skills & radius ── */}
      {tab === 'skills' && (
        <div className="profile-grid">
          <div className="profile-grid__main page-stack">
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">What you can help with</p>
                  <h2 className="card__title">Your skills</h2>
                  <p className="card__sub">
                    Pick everything you’re genuinely comfortable with. Some skills need a verified qualification before
                    they count for matching.
                  </p>
                </div>
                {skillsFlash && (
                  <span className="pill pill--emerald">
                    <CheckCircle2 size={13} /> Saved
                  </span>
                )}
              </div>

              <div className="skill-pick-grid" role="group" aria-label="Choose your skills">
                {SKILL_CATALOG.map((skill) => {
                  const active = skills.includes(skill.code);
                  return (
                    <button
                      key={skill.code}
                      type="button"
                      aria-pressed={active}
                      className={cn('skill-pick', active && 'is-active')}
                      onClick={() => toggleSkill(skill.code)}
                    >
                      <span className="skill-pick__check">{active ? <Check size={14} strokeWidth={3} /> : <Plus size={14} />}</span>
                      <span className="skill-pick__copy">
                        <b>{skill.name}</b>
                        <small>
                          {active
                            ? 'On your profile'
                            : skill.requiresQualification
                              ? 'Needs a verified qualification before it counts for matching'
                              : 'Available for everyday requests'}
                        </small>
                      </span>
                    </button>
                  );
                })}
              </div>
              <p className="card__sub card__sub--tight">
                <Info size={14} /> Selected {skills.length} of {SKILL_CATALOG.length}. At least one is required.
              </p>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">How far you’ll go</p>
                  <h2 className="card__title">Service radius</h2>
                  <p className="card__sub">
                    Your service radius helps the matching engine find requests near {city || 'your city'}. You can
                    still browse the nearby feed while you’re available.
                  </p>
                </div>
                <span className="pill pill--emerald pill--lg">
                  <MapPin size={14} /> {radius} km
                </span>
              </div>
              <div className="radius-control">
                <input
                  type="range"
                  min={1}
                  max={25}
                  step={1}
                  value={radius}
                  aria-label="Service radius in kilometres"
                  onChange={(e) => setRadius(Number(e.target.value))}
                  className="radius-slider"
                  style={{ '--fill': `${((radius - 1) / 24) * 100}%` } as CSSProperties}
                />
                <div className="radius-control__marks">
                  {[1, 5, 10, 15, 20, 25].map((km) => (
                    <button
                      key={km}
                      type="button"
                      className={cn('radius-mark', km === radius && 'is-active')}
                      onClick={() => setRadius(km)}
                    >
                      {km}
                    </button>
                  ))}
                </div>
                <div className="radius-control__legend">
                  <span>1 km · my street</span>
                  <span>25 km · across the city</span>
                </div>
              </div>
              <InlineNotice tone="neutral" icon={<ShieldCheck size={17} />}>
                SOS alerts use a separate radius set by the HelpX team (currently {settings.sosRadiusKm} km for your
                area). You can turn SOS alerts off any time in Safety &amp; alerts.
              </InlineNotice>
              <div className="card__actions">
                <Button
                  leftIcon={!savingSkills ? <Save size={16} /> : undefined}
                  loading={savingSkills}
                  disabled={!skillsDirty || skills.length === 0 || savingSkills}
                  onClick={() => void saveSkills()}
                >
                  Save skills &amp; radius
                </Button>
                <Button
                  variant="ghost"
                  disabled={!skillsDirty || savingSkills}
                  onClick={() => {
                    setSkills(p.skills);
                    setRadius(Math.min(25, Math.max(1, Math.round(p.serviceRadiusKm))));
                  }}
                >
                  Discard
                </Button>
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Training & certifications</p>
                  <h2 className="card__title">Qualifications</h2>
                  <p className="card__sub">
                    Add first-aid courses or training. A HelpX admin reviews each one before a verified badge appears.
                  </p>
                </div>
                <span className="pill pill--neutral">{p.qualifications.length} on record</span>
              </div>

              {p.qualifications.length > 0 && (
                <ul className="qual-list">
                  {p.qualifications.map((q) => {
                    const status = QUAL_STATUS[q.status] ?? { label: q.status, pill: 'pill--neutral' };
                    const typeLabel = QUALIFICATION_TYPES.find((t) => t.code === q.type)?.label ?? q.type;
                    return (
                      <li key={q.id} className="qual-row">
                        <span className="qual-row__icon">
                          <FileBadge2 size={18} />
                        </span>
                        <div className="qual-row__copy">
                          <b>{q.title}</b>
                          <small>
                            {q.issuer && q.issuer !== '-' ? `${q.issuer} · ` : ''}Submitted {formatDate(q.submittedAt)}
                            {typeLabel ? ` · ${typeLabel}` : ''}
                          </small>
                          {q.note && <small>Reviewer note: {q.note}</small>}
                        </div>
                        <span className={cn('pill', status.pill)}>{status.label}</span>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="qual-form">
                <Field label="Type" htmlFor="q-type">
                  <Select id="q-type" value={qualType} onChange={(e) => setQualType(e.target.value)}>
                    {QUALIFICATION_TYPES.map((t) => (
                      <option key={t.code} value={t.code}>
                        {t.label}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Qualification or training" htmlFor="q-title" error={qualError}>
                  <Input
                    id="q-title"
                    value={qualTitle}
                    maxLength={160}
                    placeholder="e.g. Basic First Aid & CPR"
                    onChange={(e) => setQualTitle(e.target.value)}
                  />
                </Field>
                <Field label="Issued by" htmlFor="q-issuer" optional>
                  <Input
                    id="q-issuer"
                    value={qualIssuer}
                    maxLength={160}
                    placeholder="e.g. Indian Red Cross Society"
                    onChange={(e) => setQualIssuer(e.target.value)}
                  />
                </Field>
                <Button
                  variant="secondary"
                  loading={savingQual}
                  leftIcon={!savingQual ? <Plus size={16} /> : undefined}
                  disabled={!qualTitle.trim() || savingQual}
                  onClick={() => void submitQualification()}
                >
                  Add qualification
                </Button>
              </div>
              <p className="card__sub card__sub--tight">
                <Info size={14} /> Qualifications stay “Awaiting check” until a HelpX admin reviews them. No document
                upload is collected for skill qualifications yet.
              </p>
            </section>
          </div>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <h3 className="card__title">Your offering at a glance</h3>
              <div className="tag-wrap">
                {(skills.length ? skills : p.skills).map((s) => (
                  <span key={s} className="skill-chip skill-chip--match">
                    <Check size={11} strokeWidth={3} /> {skillLabel(s)}
                  </span>
                ))}
              </div>
              <ul className="check-list check-list--compact">
                <li>
                  <MapPin size={16} /> Service radius {radius} km
                </li>
                <li>
                  <HeartHandshake size={16} /> City {city || 'not set'}
                </li>
                <li>
                  <Star size={16} />{' '}
                  {p.ratingCount > 0 ? `${p.rating.toFixed(1)}★ average rating from ${p.ratingCount} rating${p.ratingCount === 1 ? '' : 's'}` : 'No ratings yet'}
                </li>
              </ul>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <Sparkles size={17} />
              </span>
              <div>
                <b>You decide which requests to offer on</b>
                <p>
                  Skills, distance and verified qualifications help requests reach the right volunteers. Citizens choose
                  who to confirm, and you’re always free to skip a request that doesn’t feel right.
                </p>
              </div>
            </section>
            <section className="card side-card">
              <h3 className="card__title">Task history</h3>
              <p className="card__sub">
                {history.length} completed task{history.length === 1 ? '' : 's'} on record. Each one earned points and a
                citizen rating.
              </p>
              <Link to="/volunteer/tasks" className="btn btn--secondary btn--sm btn--block">
                <span className="btn__label">View task history</span>
              </Link>
            </section>
          </aside>
        </div>
      )}

      {/* ── Safety & alerts ── */}
      {tab === 'safety' && (
        <div className="profile-grid">
          <div className="profile-grid__main page-stack">
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">When you’re on duty</p>
                  <h2 className="card__title">Availability</h2>
                  <p className="card__sub">
                    Available volunteers can raise a hand on nearby requests and receive new-request alerts. Turn it off
                    whenever you need a break.
                  </p>
                </div>
                <span className={cn('pill pill--lg', p.available ? 'pill--emerald' : 'pill--neutral')}>
                  <span className={cn('live-dot', p.available ? 'live-dot--emerald' : 'live-dot--muted')} />
                  {p.available ? 'Available' : 'Off duty'}
                </span>
              </div>
              <Toggle
                checked={p.available}
                disabled={!approved}
                onChange={() => {
                  void (async () => {
                    const res = await toggleAvailability();
                    if (!res.ok) {
                      pushToast(res.error, 'error');
                      return;
                    }
                    const nowAvailable = useAppStore.getState().volunteer.profile.available;
                    pushToast(
                      nowAvailable
                        ? 'You’re available again. Nearby requests can reach you.'
                        : 'You’re off duty. You won’t receive new-request alerts or be matched to tasks.',
                      'info',
                    );
                  })();
                }}
                label={approved ? 'Available for nearby requests' : 'Verification needed first'}
                description={
                  approved
                    ? 'Appear in matching for nearby requests and receive new-request alerts while available.'
                    : 'Your verification must be approved before you can go available.'
                }
              />
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Emergency alerts</p>
                  <h2 className="card__title">SOS alerts</h2>
                  <p className="card__sub">
                    Verified adult volunteers can be alerted when a neighbour nearby raises an SOS. You only see the
                    approximate area until you acknowledge — then the exact location unlocks for you.
                  </p>
                </div>
                {isStudent ? (
                  <span className="pill pill--neutral">
                    <GraduationCap size={13} /> Students: not available
                  </span>
                ) : (
                  <span className={cn('pill', p.sosOptIn ? 'pill--emerald' : 'pill--neutral')}>
                    <Siren size={13} /> {p.sosOptIn ? 'Opted in' : 'Opted out'}
                  </span>
                )}
              </div>

              {isStudent ? (
                <InlineNotice tone="neutral" icon={<GraduationCap size={18} />} title="SOS alerts are for adult volunteers only">
                  Student volunteer accounts help with everyday requests and do not receive SOS alerts. SOS alerting is
                  reserved for verified adult volunteers (18+), so this setting is switched off for your account.
                </InlineNotice>
              ) : (
                <>
                  <Toggle
                    checked={p.sosOptIn}
                    disabled={!approved}
                    onChange={(next) => {
                      void (async () => {
                        const res = await updateProfile({ sosOptIn: next });
                        if (!res.ok) {
                          pushToast(res.error, 'error');
                          return;
                        }
                        pushToast(
                          next
                            ? `SOS alerts on. You’ll be alerted for emergencies within ${settings.sosRadiusKm} km while available.`
                            : 'SOS alerts off. You won’t be alerted for emergencies.',
                          'info',
                        );
                      })();
                    }}
                    label={approved ? 'Alert me for SOS emergencies nearby' : 'Verification needed before SOS alerts'}
                    description={
                      approved
                        ? `Only while you’re available, and only for alerts within the HelpX SOS radius (${settings.sosRadiusKm} km).`
                        : 'Your verification must be approved before you can opt in to SOS alerts.'
                    }
                  />
                  <InlineNotice tone="info" icon={<Siren size={17} />} title="What you’re committing to">
                    <ul className="notice-list">
                      <li>
                        <CheckCircle2 size={15} /> HelpX never contacts police, ambulance or fire services on your
                        behalf. The citizen is always shown a one-tap <b>Call 112</b>.
                      </li>
                      <li>
                        <CheckCircle2 size={15} /> Only acknowledge an SOS if you can safely head there or help right
                        now. You can close the alert at any time.
                      </li>
                      <li>
                        <CheckCircle2 size={15} /> Your phone number is never shared with the citizen. After you
                        acknowledge, you can see their name and exact location until the alert closes.
                      </li>
                    </ul>
                  </InlineNotice>
                </>
              )}
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Recognition</p>
                  <h2 className="card__title">Leaderboard & certificates</h2>
                  <p className="card__sub">
                    Choose whether your display name, points and completed task count appear on the volunteer
                    leaderboard. Certificates are issued to your wallet regardless of this setting.
                  </p>
                </div>
              </div>
              {isMinor ? (
                <InlineNotice tone="neutral" icon={<GraduationCap size={18} />} title="Leaderboards are for adult volunteers">
                  Volunteers under 18 aren’t listed on the public leaderboard. Your certificates and badges still work
                  normally.
                </InlineNotice>
              ) : (
                <Toggle
                  checked={p.leaderboardOptIn}
                  disabled={!approved}
                  onChange={(next) => {
                    void (async () => {
                      const res = await updateProfile({ leaderboardOptIn: next });
                      if (!res.ok) {
                        pushToast(res.error, 'error');
                        return;
                      }
                      pushToast(
                        next ? 'You’ll appear on the volunteer leaderboard.' : 'You’ve been removed from the leaderboard.',
                        'info',
                      );
                    })();
                  }}
                  label={approved ? 'Show me on the volunteer leaderboard' : 'Verification needed for the leaderboard'}
                  description={
                    approved
                      ? 'Only your display name, points and completed task count are shown publicly.'
                      : 'Your verification must be approved before you can join the leaderboard.'
                  }
                />
              )}
            </section>
          </div>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <h3 className="card__title">Your safety net</h3>
              <ul className="check-list check-list--compact">
                <li>
                  <ShieldCheck size={16} /> Never share OTPs, bank details or ID documents with a citizen.
                </li>
                <li>
                  <AlertTriangle size={16} /> No cash payments — ever. Report anyone who asks.
                </li>
                <li>
                  <Siren size={16} /> If you ever feel unsafe, call 112 first, then report it to HelpX.
                </li>
                <li>
                  <BellRing size={16} /> Only accept tasks you can safely travel to.
                </li>
              </ul>
            </section>
            <section className="card side-card">
              <h3 className="card__title">Notifications</h3>
              <p className="card__sub">See offers, confirmations, points and safety updates in one place.</p>
              <Link to="/volunteer/notifications" className="btn btn--secondary btn--sm btn--block">
                <span className="btn__label">Open notifications</span>
              </Link>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <Info size={17} />
              </span>
              <div>
                <b>How you’ll hear about updates</b>
                <p>
                  New offers, confirmations and alerts appear in HelpX notifications while the app is open and refresh
                  about every 10 seconds. HelpX doesn’t send SMS or push notifications.
                </p>
              </div>
            </section>
          </aside>
        </div>
      )}

      {/* ── Account ── */}
      {tab === 'account' && (
        <div className="profile-grid">
          <div className="profile-grid__main page-stack">
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Account type</p>
                  <h2 className="card__title">{isStudent ? 'Student volunteer' : 'Adult volunteer'}</h2>
                  <p className="card__sub">
                    {isStudent
                      ? 'For student volunteers aged 16–17 with guardian consent and an institution, or students 18+. Student accounts help with everyday requests and do not receive SOS alerts.'
                      : 'For adult volunteers aged 18+. Verified adults can opt in to SOS alerts nearby when available.'}
                  </p>
                </div>
                <span className={cn('pill pill--lg', isStudent ? 'pill--violet' : 'pill--emerald')}>
                  {isStudent ? <GraduationCap size={15} /> : <BadgeCheck size={15} />}
                  {isStudent ? 'Student' : 'Adult'}
                </span>
              </div>
              <InlineNotice tone="neutral" icon={<Info size={17} />}>
                Account type is set when you register and can’t be changed from this page.
              </InlineNotice>
              <div className="card__actions">
                <Button variant="secondary" leftIcon={<Download size={16} />} onClick={downloadMyData}>
                  Download my data
                </Button>
                <Link to="/volunteer/verification" className="btn btn--secondary btn--md">
                  <span className="btn__label">Verification documents</span>
                </Link>
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Session</p>
                  <h2 className="card__title">Sign out or leave HelpX</h2>
                  <p className="card__sub">
                    Signing out ends this session but keeps your data on the HelpX backend. Requesting deletion schedules
                    your account for removal after a grace period.
                  </p>
                </div>
              </div>
              <div className="card__actions">
                <Button
                  variant="secondary"
                  leftIcon={<LogOut size={16} />}
                  onClick={() => {
                    void (async () => {
                      await signOut();
                      pushToast('Signed out of the volunteer app.', 'info');
                      navigate('/volunteer/welcome');
                    })();
                  }}
                >
                  Sign out
                </Button>
                <Button variant="danger" leftIcon={<Trash2 size={16} />} onClick={() => setDeleteOpen(true)}>
                  Request account deletion
                </Button>
              </div>
            </section>

          </div>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <h3 className="card__title">Your record</h3>
              <ul className="check-list check-list--compact">
                <li>
                  <BadgeCheck size={16} /> Volunteer ID {p.volunteerCode}
                </li>
                <li>
                  <Award size={16} /> {p.tasksCompleted} tasks · {p.points} points
                </li>
                <li>
                  <Star size={16} />{' '}
                  {p.ratingCount > 0 ? `${p.rating.toFixed(1)}★ average rating (${p.ratingCount})` : 'No ratings yet'}
                </li>
                <li>
                  <HeartHandshake size={16} /> Joined {formatDate(p.joinedAt)}
                </li>
              </ul>
            </section>
            <section className="card side-card">
              <h3 className="card__title">Your certificates</h3>
              <p className="card__sub">
                {volunteer.certificates.filter((c) => c.status === 'valid').length} valid certificate
                {volunteer.certificates.filter((c) => c.status === 'valid').length === 1 ? '' : 's'} in your wallet.
              </p>
              <Link to="/volunteer/points" className="btn btn--secondary btn--sm btn--block">
                <span className="btn__label">Open points &amp; certificates</span>
              </Link>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <Pencil size={17} />
              </span>
              <div>
                <b>Stored on the HelpX backend</b>
                <p>
                  Your profile, verification, points and certificates come from the HelpX server, not just this browser.
                </p>
              </div>
            </section>
          </aside>
        </div>
      )}

      {/* Delete modal */}
      <Modal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete your HelpX volunteer account?"
        eyebrow="This can’t be undone"
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteOpen(false)}>
              Keep my account
            </Button>
            <Button
              variant="danger"
              loading={deleteBusy}
              leftIcon={!deleteBusy ? <Trash2 size={16} /> : undefined}
              onClick={() => {
                void (async () => {
                  setDeleteBusy(true);
                  const res = await requestDeletion('volunteer');
                  setDeleteBusy(false);
                  if (!res.ok) {
                    setDeleteOpen(false);
                    pushToast(res.error, 'error');
                    return;
                  }
                  setDeleteOpen(false);
                  pushToast('Account deletion requested. You’ve been signed out.', 'info');
                  navigate('/volunteer/welcome');
                })();
              }}
            >
              Yes, request deletion
            </Button>
          </>
        }
      >
        <div className="delete-summary">
          <p>Here’s what will happen if you continue:</p>
          <ul>
            <li>
              <CheckCircle2 size={16} /> You’ll be set to off duty, your pending offers withdrawn, and SOS and
              leaderboard opt-ins switched off.
            </li>
            <li>
              <CheckCircle2 size={16} /> Your account is scheduled for deletion after the backend’s grace period.
            </li>
            <li>
              <CheckCircle2 size={16} /> Signing in again during the grace period cancels the deletion request.
            </li>
            <li>
              <Info size={16} /> You must finish or cancel any active task first — otherwise HelpX refuses the request
              and tells you why.
            </li>
          </ul>
          <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
            You’ll lose access immediately and be signed out of the volunteer app. Finish any active task first.
          </InlineNotice>
        </div>
      </Modal>

    </div>
  );
}
