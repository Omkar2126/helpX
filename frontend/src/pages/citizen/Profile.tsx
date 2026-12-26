import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BadgeCheck,
  Bell,
  CheckCircle2,
  Download,
  Globe,
  HeartHandshake,
  Info,
  LogOut,
  Mail,
  MapPin,
  Pencil,
  Phone,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  Type,
  UserRound,
  Users,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { AREAS, LANGUAGES, languageLabel } from '../../data/catalog';
import { Avatar, Button, Field, InlineNotice, Input, Modal, Segmented, Select, Toggle } from '../../components/ui';
import { cn, formatDate } from '../../lib/utils';
import type { TrustedContact } from '../../types';

type Tab = 'details' | 'contacts' | 'settings' | 'account';

function isValidPhone(phone: string) {
  return /^\+[1-9]\d{7,14}$/.test(phone.replace(/\s+/g, ''));
}

export function CitizenProfile() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  const citizen = useAppStore((s) => s.citizen);
  const requests = useAppStore((s) => s.requests);
  const contacts = useAppStore((s) => s.trustedContacts);
  const updateProfile = useAppStore((s) => s.updateCitizenProfile);
  const addTrustedContact = useAppStore((s) => s.addTrustedContact);
  const updateTrustedContact = useAppStore((s) => s.updateTrustedContact);
  const removeTrustedContact = useAppStore((s) => s.removeTrustedContact);
  const signOut = useAppStore((s) => s.signOutCitizen);
  const requestDeletion = useAppStore((s) => s.requestAccountDeletion);

  const [tab, setTab] = useState<Tab>('details');
  const [name, setName] = useState(citizen.profile.name);
  const [area, setArea] = useState(citizen.profile.area);
  const [language, setLanguage] = useState(citizen.profile.language);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  const [contactOpen, setContactOpen] = useState(false);
  const [editing, setEditing] = useState<TrustedContact | null>(null);
  const [cName, setCName] = useState('');
  const [cRelation, setCRelation] = useState('Family');
  const [cPhone, setCPhone] = useState('');
  const [cError, setCError] = useState<string | null>(null);
  const [removeTarget, setRemoveTarget] = useState<TrustedContact | null>(null);

  const [deleteOpen, setDeleteOpen] = useState(false);

  // Keep local form in sync if demo is reset from elsewhere.
  useEffect(() => {
    setName(citizen.profile.name);
    setArea(citizen.profile.area);
    setLanguage(citizen.profile.language);
  }, [citizen.profile.name, citizen.profile.email, citizen.profile.area, citizen.profile.language]);

  const myRequests = useMemo(
    () => requests.filter((r) => r.citizenId === citizen.profile.id && r.source !== 'feed'),
    [requests, citizen.profile.id],
  );
  const completed = myRequests.filter((r) => r.status === 'completed');
  const dirty =
    name.trim() !== citizen.profile.name ||
    area !== citizen.profile.area ||
    language !== citizen.profile.language;

  const saveProfile = async () => {
    if (name.trim().length < 2) {
      setProfileError('Please enter your full name.');
      return;
    }
    if (area.trim().length < 2) {
      setProfileError('Please enter your neighbourhood or locality.');
      return;
    }
    setProfileError(null);
    const res = await updateProfile({
      name: name.trim(),
      area: area.trim(),
      language,
    });
    if (!res.ok) {
      setProfileError(res.error);
      return;
    }
    setSavedFlash(true);
    window.setTimeout(() => setSavedFlash(false), 2200);
    pushToast('Profile updated.', 'success');
  };

  const openAddContact = () => {
    setEditing(null);
    setCName('');
    setCRelation('Family');
    setCPhone('+91 ');
    setCError(null);
    setContactOpen(true);
  };

  const openEditContact = (c: TrustedContact) => {
    setEditing(c);
    setCName(c.name);
    setCRelation(c.relation);
    setCPhone(c.phone);
    setCError(null);
    setContactOpen(true);
  };

  const submitContact = async () => {
    const cleanPhone = cPhone.replace(/[\s-]/g, '');
    if (cName.trim().length < 2) {
      setCError('Add your contact’s name.');
      return;
    }
    if (!isValidPhone(cleanPhone)) {
      setCError('Enter a phone number with country code, e.g. +919810012345.');
      return;
    }
    if (editing) {
      const res = await updateTrustedContact(editing.id, { name: cName.trim(), relation: cRelation, phone: cleanPhone });
      if (!res.ok) {
        setCError(res.error);
        return;
      }
      pushToast(`${cName.trim()} updated.`, 'success');
    } else {
      const res = await addTrustedContact({ name: cName.trim(), relation: cRelation, phone: cleanPhone, notifyOnSos: true });
      if (!res.ok) {
        setCError(res.error);
        return;
      }
      pushToast(`${cName.trim()} added to your trusted circle.`, 'success');
    }
    setContactOpen(false);
  };

  const downloadMyData = () => {
    const data = {
      exportedAt: new Date().toISOString(),
      note: 'Export of the data loaded in this browser session from your HelpX account.',
      profile: citizen.profile,
      verification: citizen.verification,
      trustedContacts: contacts,
      requests: myRequests,
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'helpx-my-data.json';
    a.click();
    URL.revokeObjectURL(url);
    pushToast('Your data export has been downloaded.', 'success');
  };

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Your account</p>
          <h1 className="page-title">Profile &amp; settings</h1>
          <p className="page-lede">Your details, trusted contacts, accessibility and privacy — all in one place.</p>
        </div>
        <span className={cn('pill', citizen.verification.status === 'approved' ? 'pill--emerald' : 'pill--amber', 'pill--lg')}>
          {citizen.verification.status === 'approved' ? <BadgeCheck size={15} /> : <AlertTriangle size={15} />}
          {citizen.verification.status === 'approved'
            ? 'Verified'
            : citizen.verification.status === 'pending'
              ? 'Verification pending'
              : citizen.verification.status === 'rejected' || citizen.verification.status === 'resubmission_requested'
                ? 'Verification needs attention'
                : citizen.verification.status === 'revoked'
                  ? 'Verification revoked'
                  : citizen.verification.status === 'expired'
                    ? 'Verification expired'
                    : 'Not verified yet'}
        </span>
      </header>

      {/* Profile hero */}
      <section className="profile-hero">
        <div className="profile-hero__main">
          <Avatar name={citizen.profile.name} color="#B85C45" size="xl" />
          <div>
            <h2>{citizen.profile.name}</h2>
            <p className="profile-hero__meta">
              <span>
                <Phone size={14} /> {citizen.profile.phone}
              </span>
              <span>
                <MapPin size={14} /> {citizen.profile.area}
              </span>
              <span>
                <HeartHandshake size={14} /> With HelpX since {formatDate(citizen.profile.joinedAt)}
              </span>
            </p>
          </div>
        </div>
        <div className="profile-hero__stats">
          <div>
            <b>{myRequests.length}</b>
            <span>requests</span>
          </div>
          <div>
            <b>{completed.length}</b>
            <span>completed</span>
          </div>
          <div>
            <b>{contacts.length}</b>
            <span>trusted contacts</span>
          </div>
        </div>
      </section>

      <Segmented<Tab>
        ariaLabel="Profile sections"
        value={tab}
        onChange={setTab}
        options={[
          { value: 'details', label: 'Profile' },
          { value: 'contacts', label: 'Trusted contacts', count: contacts.length },
          { value: 'settings', label: 'Settings' },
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
                <p className="card__sub">Volunteers only ever see your first name and last initial before you confirm them.</p>
              </div>
              {savedFlash && (
                <span className="pill pill--emerald">
                  <CheckCircle2 size={13} /> Saved
                </span>
              )}
            </div>
            <div className="form-grid form-grid--2">
              <Field label="Full name" htmlFor="cp-name" hint="Shown to your confirmed volunteer and on your requests.">
                <Input id="cp-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={50} />
              </Field>
              <Field label="Phone number" htmlFor="cp-phone" hint="Changing your number needs OTP verification in production.">
                <div className="input-wrap">
                  <Phone size={16} className="input-wrap__icon" />
                  <Input id="cp-phone" className="input--with-icon" value={citizen.profile.phone || 'Not added'} readOnly />
                </div>
              </Field>
              <Field label="Email address" htmlFor="cp-email" hint="Your sign-in email can’t be changed here.">
                <div className="input-wrap">
                  <Mail size={16} className="input-wrap__icon" />
                  <Input id="cp-email" type="email" className="input--with-icon" value={citizen.profile.email} readOnly />
                </div>
              </Field>
              <Field label="Neighbourhood" htmlFor="cp-area" hint="Used to find volunteers nearby.">
                <Select
                  id="cp-area"
                  value={area}
                  onChange={(e) => setArea(e.target.value)}
                >
                  {AREAS.map((a) => (
                    <option key={a.name} value={a.name}>
                      {a.name}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            {profileError && (
              <InlineNotice tone="danger" icon={<AlertTriangle size={17} />}>
                {profileError}
              </InlineNotice>
            )}
            <div className="card__actions">
              <Button leftIcon={<Save size={16} />} disabled={!dirty} onClick={() => void saveProfile()}>
                Save changes
              </Button>
              {dirty && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setName(citizen.profile.name);
                    setArea(citizen.profile.area);
                    setLanguage(citizen.profile.language);
                    setProfileError(null);
                  }}
                >
                  Discard
                </Button>
              )}
            </div>
          </section>

          <aside className="profile-grid__side">
            <section className="card card--tinted">
              <h3 className="card__title">Identity &amp; verification</h3>
              <dl className="side-facts">
                <div>
                  <dt>Account ID</dt>
                  <dd className="mono">{citizen.profile.id ? `…${citizen.profile.id.slice(-8)}` : '—'}</dd>
                </div>
                <div>
                  <dt>Status</dt>
                  <dd>
                    {citizen.verification.status === 'approved'
                      ? 'Verified'
                      : citizen.verification.status === 'pending'
                        ? 'In review'
                        : citizen.verification.status === 'rejected' || citizen.verification.status === 'resubmission_requested'
                          ? 'Needs attention'
                          : citizen.verification.status === 'revoked'
                            ? 'Revoked'
                            : citizen.verification.status === 'expired'
                              ? 'Expired'
                              : 'Not started'}
                  </dd>
                </div>
                <div>
                  <dt>Document</dt>
                  <dd>{citizen.verification.documentType ?? 'Not submitted'}</dd>
                </div>
              </dl>
              <Link to="/citizen/verification" className="text-link text-link--sm">
                Manage verification <ArrowRight size={14} />
              </Link>
            </section>

            <section className="card">
              <h3 className="card__title">What others can see</h3>
              <ul className="privacy-list">
                <li>
                  <CheckCircle2 size={15} /> Before you confirm: “{citizen.profile.name ? `${citizen.profile.name.split(' ')[0]} ${citizen.profile.name.split(' ').slice(-1)[0]?.[0] ?? ''}.` : 'You'}” and “{citizen.profile.area || 'your area'}”
                </li>
                <li>
                  <CheckCircle2 size={15} /> After you confirm: your full name, exact address and phone number — that volunteer only
                </li>
                <li className="is-hidden">
                  <Trash2 size={15} /> Never shown: ID documents, date of birth, email
                </li>
              </ul>
              <Link to="/citizen/notifications" className="text-link text-link--sm">
                View notifications <ArrowRight size={14} />
              </Link>
            </section>
          </aside>
        </div>
      )}

      {/* ── Trusted contacts ── */}
      {tab === 'contacts' && (
        <div className="profile-grid">
          <section className="card">
            <div className="card__head">
              <div>
                <p className="eyebrow">Your circle</p>
                <h2 className="card__title">Trusted contacts</h2>
                <p className="card__sub">
                  Up to 5 people who are recorded with every SOS alert you raise, so responders know who to call.
                </p>
              </div>
              <Button leftIcon={<Plus size={16} />} disabled={contacts.length >= 5} onClick={openAddContact}>
                Add contact
              </Button>
            </div>

            {contacts.length === 0 ? (
              <div className="contacts-empty">
                <Users size={28} />
                <h3>No trusted contacts yet</h3>
                <p>Add a family member, friend or neighbour you’d want told if you ever raise an SOS.</p>
                <Button leftIcon={<Plus size={16} />} onClick={openAddContact}>
                  Add your first contact
                </Button>
              </div>
            ) : (
              <ul className="trusted-list">
                {contacts.map((c) => (
                  <li key={c.id}>
                    <Avatar name={c.name} color="#7A6A54" size="md" />
                    <div className="trusted-list__copy">
                      <b>{c.name}</b>
                      <small>
                        {c.relation} · {c.phone}
                      </small>
                    </div>
                    <div className="trusted-list__notify">
                      <Toggle
                        checked={c.notifyOnSos}
                        onChange={(next) => {
                          updateTrustedContact(c.id, { notifyOnSos: next });
                          pushToast(next ? `${c.name} will be recorded on future SOS alerts.` : `${c.name} won’t be recorded on SOS alerts.`, 'info');
                        }}
                        label="Include on SOS"
                      />
                    </div>
                    <div className="trusted-list__actions">
                      <button type="button" className="icon-btn icon-btn--soft icon-btn--sm" aria-label={`Edit ${c.name}`} onClick={() => openEditContact(c)}>
                        <Pencil size={15} />
                      </button>
                      <button type="button" className="icon-btn icon-btn--danger icon-btn--sm" aria-label={`Remove ${c.name}`} onClick={() => setRemoveTarget(c)}>
                        <Trash2 size={15} />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <InlineNotice tone="info" icon={<Info size={17} />} title="How trusted contacts are used in HelpX">
              When you raise an SOS, contacts marked “Include on SOS” are attached to the alert record for admins and
              responders. HelpX does not send SMS or calls to them — call them yourself if you need them.
            </InlineNotice>
          </section>

          <aside className="profile-grid__side">
            <section className="card card--tinted">
              <h3 className="card__title">Who should be on your list?</h3>
              <ul className="tip-list">
                <li>
                  <Users size={17} />
                  <span>Someone who answers their phone and lives nearby or knows your address.</span>
                </li>
                <li>
                  <Phone size={17} />
                  <span>A family member and a neighbour are a good mix.</span>
                </li>
                <li>
                  <ShieldCheck size={17} />
                  <span>Only share their number with their permission — and only for emergencies.</span>
                </li>
              </ul>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <Bell size={17} />
              </span>
              <div>
                <b>In an emergency, call them too</b>
                <p>HelpX doesn’t call or text your contacts for you. On an active SOS you can tap their number to call them directly.</p>
              </div>
            </section>
          </aside>
        </div>
      )}

      {/* ── Settings ── */}
      {tab === 'settings' && (
        <div className="profile-grid">
          <div className="profile-stack">
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Accessibility</p>
                  <h2 className="card__title">Make HelpX easier to read</h2>
                  <p className="card__sub">These preferences apply on this device only.</p>
                </div>
              </div>
              <div className="settings-list">
                <div className="settings-row">
                  <span className="settings-row__icon">
                    <Type size={18} />
                  </span>
                  <Toggle
                    checked={citizen.profile.largerText}
                    onChange={(next) => {
                      updateProfile({ largerText: next });
                      pushToast(next ? 'Larger text turned on.' : 'Larger text turned off.', 'info');
                    }}
                    label="Larger text"
                    description="Increases body text and button labels across the citizen app."
                  />
                </div>
                <div className="settings-row">
                  <span className="settings-row__icon">
                    <Globe size={18} />
                  </span>
                  <div className="settings-row__col">
                    <b>Language</b>
                    <p>Choose the language for labels. Content you type is never translated.</p>
                    <Select
                      aria-label="Language"
                      value={language}
                      onChange={(e) => setLanguage(e.target.value)}
                      style={{ maxWidth: 260 }}
                    >
                      {LANGUAGES.some((l) => l.code === language) ? null : <option value={language}>{language}</option>}
                      {LANGUAGES.map((l) => (
                        <option key={l.code} value={l.code}>
                          {l.label}
                        </option>
                      ))}
                    </Select>
                    <p className="settings-note">
                      <Info size={14} /> {languageLabel(language)} is saved with “Save changes”.
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Notifications</p>
                  <h2 className="card__title">What we tell you about</h2>
                  <p className="card__sub">
                    Updates — volunteer offers, task status, verification decisions and SOS activity — arrive in your
                    HelpX notifications inbox. No push notification or SMS is sent.
                  </p>
                </div>
              </div>
              <div className="card__actions">
                <Link to="/citizen/notifications" className="btn btn--secondary btn--md">
                  <span className="btn__label">Open notifications</span>
                </Link>
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Your data</p>
                  <h2 className="card__title">Export or review your information</h2>
                  <p className="card__sub">Download a copy of the profile, requests, verification summary and trusted contacts loaded in this session.</p>
                </div>
              </div>
              <div className="card__actions">
                <Button variant="secondary" leftIcon={<Download size={16} />} onClick={downloadMyData}>
                  Download my data (JSON)
                </Button>
                <Link to="/citizen/verification" className="btn btn--ghost btn--md">
                  <span className="btn__label">Review verification documents</span>
                </Link>
              </div>
            </section>
          </div>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <span className="side-card__tip-icon">
                <ShieldCheck size={17} />
              </span>
              <h3 className="card__title">Privacy by default</h3>
              <p className="card__sub">
                HelpX is built so your address and phone number are never shown on the volunteer feed. You decide who
                gets them by confirming a volunteer.
              </p>
              <ul className="check-list check-list--compact">
                <li>
                  <CheckCircle2 size={16} /> First name + approximate area before confirmation
                </li>
                <li>
                  <CheckCircle2 size={16} /> Exact location and phone only after you confirm
                </li>
                <li>
                  <CheckCircle2 size={16} /> Photo proof only with your explicit consent
                </li>
              </ul>
            </section>
            <section className="card side-card side-card--sos">
              <div className="side-card__sos-head">
                <span className="side-card__sos-icon">
                  <Phone size={18} />
                </span>
                <h3 className="card__title">Emergency numbers</h3>
              </div>
              <ul className="emergency-numbers">
                <li>
                  <b>112</b>
                  <span>All emergencies · ambulance, police, fire</span>
                </li>
                <li>
                  <b>1091</b>
                  <span>Women’s helpline · Delhi</span>
                </li>
                <li>
                  <b>14416</b>
                  <span>Tele-MANAS mental health helpline</span>
                </li>
              </ul>
            </section>
          </aside>
        </div>
      )}

      {/* ── Account ── */}
      {tab === 'account' && (
        <div className="profile-grid">
          <div className="profile-stack">
            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">Session</p>
                  <h2 className="card__title">Sign out on this device</h2>
                  <p className="card__sub">You’ll need your email and password to sign back in. Your account stays on the HelpX server.</p>
                </div>
              </div>
              <div className="card__actions">
                <Button
                  variant="secondary"
                  leftIcon={<LogOut size={16} />}
                  onClick={() => {
                    void signOut().then(() => {
                      pushToast('You’ve been signed out of the citizen app.', 'info');
                      navigate('/citizen/welcome');
                    });
                  }}
                >
                  Sign out
                </Button>
              </div>
            </section>

            <section className="card card--danger-zone">
              <div className="card__head">
                <div>
                  <p className="eyebrow eyebrow--coral">Danger zone</p>
                  <h2 className="card__title">Delete your HelpX account</h2>
                  <p className="card__sub">
                    This asks HelpX to erase your profile, requests, trusted contacts and verification documents. It
                    can’t be undone.
                  </p>
                </div>
              </div>
              <InlineNotice tone="warning" icon={<AlertTriangle size={17} />} title="Deletion takes 30 days">
                Your account is scheduled for deletion now and erased after a 30-day grace period; anonymised safety
                records may be kept where required. Signing in again before the grace period ends cancels the request.
              </InlineNotice>
              <div className="card__actions">
                <Button variant="danger" leftIcon={<Trash2 size={16} />} onClick={() => setDeleteOpen(true)}>
                  Request account deletion
                </Button>
              </div>
            </section>
          </div>

          <aside className="profile-grid__side">
            <section className="card side-card">
              <h3 className="card__title">Quick links</h3>
              <p className="card__sub">Everything tied to your account.</p>
              <div className="side-card__actions">
                <Link to="/citizen/verification" className="btn btn--secondary btn--md btn--block">
                  <span className="btn__label">Verification</span>
                </Link>
                <Link to="/citizen/notifications" className="btn btn--ghost btn--md btn--block">
                  <span className="btn__label">Go to notifications</span>
                </Link>
              </div>
            </section>
            <section className="card side-card side-card--tip">
              <span className="side-card__tip-icon">
                <UserRound size={17} />
              </span>
              <div>
                <b>Need help with your account?</b>
                <p>
                  Contact the HelpX team through your verification centre or the support email configured by your admins.
                </p>
              </div>
            </section>
          </aside>
        </div>
      )}

      {/* Add/edit contact modal */}
      <Modal
        open={contactOpen}
        onClose={() => setContactOpen(false)}
        title={editing ? `Edit ${editing.name}` : 'Add a trusted contact'}
        eyebrow="Your circle"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setContactOpen(false)}>
              Cancel
            </Button>
            <Button leftIcon={<Plus size={16} />} onClick={() => void submitContact()}>
              {editing ? 'Save contact' : 'Add contact'}
            </Button>
          </>
        }
      >
        <div className="contact-form">
          <Field label="Their name" htmlFor="tc-name">
            <Input id="tc-name" value={cName} onChange={(e) => setCName(e.target.value)} placeholder="e.g. Sunita Sharma" maxLength={40} />
          </Field>
          <Field label="Relationship" htmlFor="tc-relation">
            <Select id="tc-relation" value={cRelation} onChange={(e) => setCRelation(e.target.value)}>
              {['Family', 'Friend', 'Neighbour', 'Caregiver', 'Other'].map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Phone number" htmlFor="tc-phone" hint="Include country code, e.g. +91 98100 12345." error={cError}>
            <Input id="tc-phone" value={cPhone} onChange={(e) => setCPhone(e.target.value.replace(/[^\d+\s-]/g, ''))} placeholder="+91 98100 12345" />
          </Field>
          <InlineNotice tone="neutral" icon={<Info size={16} />}>
            Make sure they’re happy to be listed. HelpX does not send SMS or calls to them.
          </InlineNotice>
        </div>
      </Modal>

      {/* Remove contact modal */}
      <Modal
        open={Boolean(removeTarget)}
        onClose={() => setRemoveTarget(null)}
        title={removeTarget ? `Remove ${removeTarget.name}?` : ''}
        eyebrow="Trusted contacts"
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRemoveTarget(null)}>
              Keep contact
            </Button>
            <Button
              variant="danger"
              leftIcon={<Trash2 size={16} />}
              onClick={() => {
                if (removeTarget) {
                  removeTrustedContact(removeTarget.id);
                  pushToast(`${removeTarget.name} removed from your trusted contacts.`, 'info');
                }
                setRemoveTarget(null);
              }}
            >
              Remove
            </Button>
          </>
        }
      >
        <p className="modal-fine">
          They won’t be recorded with future SOS alerts. Your past alerts keep the contacts they were raised with.
        </p>
      </Modal>

      {/* Delete account modal */}
      <Modal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Delete your HelpX account?"
        eyebrow="This can’t be undone"
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteOpen(false)}>
              Keep my account
            </Button>
            <Button
              variant="danger"
              leftIcon={<Trash2 size={16} />}
              onClick={() => {
                setDeleteOpen(false);
                void requestDeletion('citizen').then((res) => {
                  if (!res.ok) {
                    pushToast(res.error, 'error');
                    return;
                  }
                  pushToast('Account deletion requested. You’ve been signed out.', 'info');
                  navigate('/citizen/welcome');
                });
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
              <CheckCircle2 size={16} /> Your profile, trusted contacts and past requests will be scheduled for deletion.
            </li>
            <li>
              <CheckCircle2 size={16} /> Your verification documents will be erased after the 30-day grace period.
            </li>
            <li>
              <CheckCircle2 size={16} /> An active SOS cannot be deleted until it’s closed.
            </li>
            <li>
              <Info size={16} /> Signing back in before 30 days cancels the pending deletion.
            </li>
          </ul>
          <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
            You’ll lose access immediately and be signed out of the citizen app.
          </InlineNotice>
        </div>
      </Modal>

    </div>
  );
}

function SparklesIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" />
      <path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z" />
    </svg>
  );
}
