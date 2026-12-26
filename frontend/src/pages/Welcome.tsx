import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  ChevronLeft,
  HeartHandshake,
  KeyRound,
  Lock,
  MessageSquareText,
  ShieldCheck,
  Smartphone,
  Sparkles,
  UserRound,
} from 'lucide-react';
import { useAppStore } from '../store/useAppStore';
import { useToastStore } from '../store/useToast';
import { Button, Field, Input, Logo, Segmented, Select } from '../components/ui';
import { AREAS, LANGUAGES } from '../data/catalog';
import { cn } from '../lib/utils';

/* ─────────────────────────── Shared auth layout ─────────────────────────── */

function AuthLayout({
  tone,
  children,
  aside,
}: {
  tone: 'citizen' | 'volunteer' | 'admin';
  children: React.ReactNode;
  aside: React.ReactNode;
}) {
  return (
    <div className={cn('auth', `auth--${tone}`)}>
      <aside className="auth__aside">{aside}</aside>
      <main className="auth__main">
        <div className="auth__topbar">
          <Link to="/" className="auth__back">
            <ChevronLeft size={16} /> All apps
          </Link>
          <Link to="/" className="auth__mini-logo" aria-label="HelpX home">
            <Logo size="sm" />
          </Link>
        </div>
        <div className="auth__panel">{children}</div>
        <p className="auth__footnote">
          Accounts use email and password · No SMS is sent by HelpX · Never share your password
        </p>
      </main>
    </div>
  );
}

function ageFromDob(dob: string): number | null {
  if (!dob) return null;
  const d = new Date(`${dob}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  const now = new Date();
  let age = now.getFullYear() - d.getFullYear();
  const m = now.getMonth() - d.getMonth();
  if (m < 0 || (m === 0 && now.getDate() < d.getDate())) age -= 1;
  return age;
}

const PHONE_RE = /^\+[1-9]\d{7,14}$/;

function normalizePhone(raw: string): string | undefined {
  const trimmed = raw.replace(/[\s-]/g, '').trim();
  if (!trimmed) return undefined;
  if (trimmed.startsWith('+')) return trimmed;
  if (/^\d{10}$/.test(trimmed)) return `+91${trimmed}`;
  return trimmed;
}

/* ─────────────────────────── Citizen onboarding ─────────────────────────── */

const CITIZEN_SLIDES = [
  {
    icon: HeartHandshake,
    title: 'Ask for the small things — and the sudden ones',
    body: 'Groceries upstairs, a bulb that needs changing, a walk to the pharmacy. Say what you need in your own words.',
  },
  {
    icon: ShieldCheck,
    title: 'You choose who helps',
    body: 'Verified volunteers raise their hand. You see their skills, rating and completed tasks — then you confirm the person you feel comfortable with.',
  },
  {
    icon: Smartphone,
    title: 'Your address stays private',
    body: 'Until you confirm someone, helpers only see your first name and approximate area. Nothing more.',
  },
];

export function CitizenWelcome() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);
  const signIn = useAppStore((s) => s.signIn);
  const registerCitizen = useAppStore((s) => s.registerCitizen);
  const signedIn = useAppStore((s) => s.citizen.signedIn);
  const name = useAppStore((s) => s.citizen.profile.name);

  const [step, setStep] = useState<'intro' | 'auth'>('intro');
  const [mode, setMode] = useState<'signin' | 'register'>('signin');
  const [slide, setSlide] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // sign in
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // register
  const [fullName, setFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [phone, setPhone] = useState('');
  const [dob, setDob] = useState('');
  const [locality, setLocality] = useState(AREAS[0].name);
  const [language, setLanguage] = useState('en');

  const ActiveIcon = CITIZEN_SLIDES[slide].icon;

  const doSignIn = async () => {
    setError(null);
    if (!email.includes('@')) {
      setError('Enter the email address you registered with.');
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    setBusy(true);
    const res = await signIn(email, password);
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    if (res.data !== 'citizen') {
      // Signed in with a volunteer/admin account — sign back out and explain.
      await useAppStore.getState().adminLogout();
      setError('That account is not a citizen account. Use the volunteer or admin sign-in instead.');
      return;
    }
    pushToast('Welcome back.', 'success');
    navigate('/citizen/home', { replace: true });
  };

  const doRegister = async () => {
    setError(null);
    if (fullName.trim().length < 2) {
      setError('Enter your full name.');
      return;
    }
    if (!regEmail.includes('@')) {
      setError('Enter a valid email address.');
      return;
    }
    if (regPassword.length < 8) {
      setError('Choose a password of at least 8 characters.');
      return;
    }
    const normalizedPhone = normalizePhone(phone);
    if (normalizedPhone && !PHONE_RE.test(normalizedPhone)) {
      setError('Enter the phone number as +91XXXXXXXXXX (or leave it blank).');
      return;
    }
    setBusy(true);
    const res = await registerCitizen({
      fullName,
      email: regEmail,
      password: regPassword,
      phone: normalizedPhone,
      preferredLanguage: language,
      dateOfBirth: dob || undefined,
      locality,
      city: 'New Delhi',
      state: 'Delhi',
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    pushToast('Account created. Next: verify your identity.', 'success');
    navigate('/citizen/verification', { replace: true });
  };

  return (
    <AuthLayout
      tone="citizen"
      aside={
        <>
          <div className="auth__aside-top">
            <Logo tone="light" />
            <span className="auth__aside-pill">Citizen app</span>
          </div>
          <div className="auth__aside-body">
            <span className="auth__aside-eyebrow">Help, without the awkwardness</span>
            <h1>
              You don’t have to
              <br />
              manage alone.
            </h1>
            <p>
              HelpX is a quiet little network of verified neighbours across South Delhi. Ask for a hand. Choose who
              comes. Stay in control the whole way.
            </p>
            <ul className="auth__points">
              <li>
                <BadgeCheck size={17} /> Volunteers are ID-checked and reviewed by a human admin
              </li>
              <li>
                <BadgeCheck size={17} /> Exact address is shared only with the volunteer you confirm
              </li>
              <li>
                <BadgeCheck size={17} /> For medical emergencies HelpX shows SOS and advises calling 112
              </li>
            </ul>
            <figure className="auth__quote">
              <blockquote>
                “I needed someone to walk with me to the chemist. I described what I needed, picked a verified
                volunteer, and she walked with me.”
              </blockquote>
              <figcaption>
                <span className="avatar avatar--sm" style={{ background: '#C96A4B' }} aria-hidden>
                  AS
                </span>
                <span>
                  <b>Ananya S.</b>
                  <small>Lodhi Colony · Citizen</small>
                </span>
              </figcaption>
            </figure>
          </div>
          <div className="auth__aside-foot">
            <span>Already have an account?</span>
            <button
              type="button"
              className="auth__text-link"
              onClick={() => {
                setMode('signin');
                setStep('auth');
                setError(null);
              }}
            >
              Sign in <ArrowRight size={14} />
            </button>
          </div>
        </>
      }
    >
      {step === 'intro' && (
        <div className="onboard">
          <div className="onboard__head">
            <p className="eyebrow">Welcome to HelpX</p>
            <h2>Hello, neighbour.</h2>
            <p className="onboard__lede">Three quick things to know before you ask for your first hand.</p>
          </div>

          <div className="onboard__slide" key={slide}>
            <span className="onboard__slide-icon">
              <ActiveIcon size={26} strokeWidth={1.8} />
            </span>
            <span className="onboard__slide-count">
              0{slide + 1} / 0{CITIZEN_SLIDES.length}
            </span>
            <h3>{CITIZEN_SLIDES[slide].title}</h3>
            <p>{CITIZEN_SLIDES[slide].body}</p>
          </div>

          <div className="onboard__dots" role="tablist" aria-label="Introduction slides">
            {CITIZEN_SLIDES.map((s, i) => (
              <button
                key={s.title}
                type="button"
                role="tab"
                aria-selected={i === slide}
                aria-label={`Slide ${i + 1}: ${s.title}`}
                className={cn('onboard__dot', i === slide && 'is-active')}
                onClick={() => setSlide(i)}
              />
            ))}
          </div>

          <div className="onboard__actions">
            {slide > 0 ? (
              <Button variant="ghost" leftIcon={<ArrowLeft size={16} />} onClick={() => setSlide((s) => s - 1)}>
                Back
              </Button>
            ) : (
              <span />
            )}
            {slide < CITIZEN_SLIDES.length - 1 ? (
              <Button rightIcon={<ArrowRight size={16} />} onClick={() => setSlide((s) => s + 1)}>
                Next
              </Button>
            ) : (
              <Button
                size="lg"
                rightIcon={<ArrowRight size={17} />}
                onClick={() => {
                  setMode('signin');
                  setStep('auth');
                  setError(null);
                }}
              >
                Continue
              </Button>
            )}
          </div>

          <p className="onboard__small">
            {signedIn ? (
              <>
                You’re already signed in on this device as <b>{name || 'a citizen'}</b>.{' '}
                <Link to="/citizen/home" className="text-link">
                  Go to your home
                </Link>
              </>
            ) : (
              'By continuing you agree to our community guidelines: be kind, be honest, and never share someone else’s address or number.'
            )}
          </p>
        </div>
      )}

      {step === 'auth' && (
        <div className="onboard">
          <button type="button" className="auth__step-back" onClick={() => { setStep('intro'); setError(null); }}>
            <ArrowLeft size={15} /> Back
          </button>
          <div className="onboard__head">
            <p className="eyebrow">Citizen account</p>
            <h2>{mode === 'signin' ? 'Welcome back.' : 'Create your account.'}</h2>
            <p className="onboard__lede">
              {mode === 'signin'
                ? 'Sign in with the email and password you registered with.'
                : 'Your name, email and password first. You’ll verify your identity in the next step.'}
            </p>
          </div>

          <Segmented
            ariaLabel="Citizen account"
            value={mode}
            onChange={(v) => { setMode(v); setError(null); }}
            options={[
              { value: 'signin', label: 'Sign in' },
              { value: 'register', label: 'Create account' },
            ]}
          />

          {mode === 'signin' ? (
            <form
              className="onboard__form"
              onSubmit={(e) => {
                e.preventDefault();
                void doSignIn();
              }}
            >
              <Field label="Email">
                <Input
                  type="email"
                  autoComplete="username"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </Field>
              <Field label="Password">
                <Input
                  type="password"
                  autoComplete="current-password"
                  placeholder="Your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              {error && <p className="field__error">{error}</p>}
              <Button type="submit" size="lg" block loading={busy} rightIcon={!busy ? <ArrowRight size={17} /> : undefined}>
                {busy ? 'Signing in…' : 'Sign in'}
              </Button>
            </form>
          ) : (
            <form
              className="onboard__form"
              onSubmit={(e) => {
                e.preventDefault();
                void doRegister();
              }}
            >
              <Field label="Full name">
                <Input autoComplete="name" placeholder="e.g. Ananya Sharma" value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </Field>
              <Field label="Email">
                <Input type="email" autoComplete="email" placeholder="you@example.com" value={regEmail} onChange={(e) => setRegEmail(e.target.value)} />
              </Field>
              <Field label="Password" hint="At least 8 characters.">
                <Input type="password" autoComplete="new-password" value={regPassword} onChange={(e) => setRegPassword(e.target.value)} />
              </Field>
              <Field label="Mobile number" optional hint="In international format, e.g. +919810011221. Used only for your volunteer coordination and SOS contacts.">
                <Input type="tel" autoComplete="tel" placeholder="+919810011221" value={phone} onChange={(e) => setPhone(e.target.value)} />
              </Field>
              <Field label="Date of birth" optional>
                <Input type="date" value={dob} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDob(e.target.value)} />
              </Field>
              <Field label="Approximate area" hint="Helpers only ever see your approximate area, never your address.">
                <Select value={locality} onChange={(e) => setLocality(e.target.value)}>
                  {AREAS.map((a) => (
                    <option key={a.name} value={a.name}>
                      {a.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Preferred language">
                <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                  {LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.label}
                    </option>
                  ))}
                </Select>
              </Field>
              {error && <p className="field__error">{error}</p>}
              <Button type="submit" size="lg" block loading={busy} rightIcon={!busy ? <ArrowRight size={17} /> : undefined}>
                {busy ? 'Creating account…' : 'Create account'}
              </Button>
              <p className="onboard__small">City and state default to New Delhi, Delhi. You can change them in your profile.</p>
            </form>
          )}

          <div className="onboard__demo-hint">
            <KeyRound size={16} />
            <div>
              <b>Seeded demo accounts</b>
              <span>
                Citizens: citizen01@helpx.dev … citizen15@helpx.dev · password <b>helpx-demo-123</b>
              </span>
            </div>
          </div>
        </div>
      )}
    </AuthLayout>
  );
}

/* ─────────────────────────── Volunteer onboarding ─────────────────────────── */

const VOLUNTEER_SLIDES = [
  {
    icon: Sparkles,
    title: 'Give the time you actually have',
    body: 'Twenty minutes carrying groceries counts. So does an hour of maths practice. No long-term commitment.',
  },
  {
    icon: ShieldCheck,
    title: 'You’re verified before you knock',
    body: 'Citizens know you were ID-checked and reviewed by an admin. Approved adult volunteers get a volunteer code.',
  },
  {
    icon: HeartHandshake,
    title: 'You choose what to accept',
    body: 'Express interest in a request. The citizen confirms you. Only then do you see the exact address.',
  },
];

export function VolunteerWelcome() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);
  const signIn = useAppStore((s) => s.signIn);
  const registerVolunteer = useAppStore((s) => s.registerVolunteer);
  const institutions = useAppStore((s) => s.institutions);
  const signedIn = useAppStore((s) => s.volunteer.signedIn);
  const name = useAppStore((s) => s.volunteer.profile.name);

  const [step, setStep] = useState<'intro' | 'account' | 'auth'>('intro');
  const [mode, setMode] = useState<'signin' | 'register'>('signin');
  const [slide, setSlide] = useState(0);
  const [accountType, setAccountType] = useState<'student' | 'adult'>('adult');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // sign in
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // register
  const [fullName, setFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [phone, setPhone] = useState('');
  const [dob, setDob] = useState('');
  const [institutionId, setInstitutionId] = useState('');
  const [guardianConsent, setGuardianConsent] = useState(false);
  const [guardianContact, setGuardianContact] = useState('');
  const [city, setCity] = useState('New Delhi');

  const ActiveIcon = VOLUNTEER_SLIDES[slide].icon;
  const age = useMemo(() => ageFromDob(dob), [dob]);
  const isMinor = age !== null && age < 18;
  const needsInstitution = accountType === 'student' || isMinor;

  const doSignIn = async () => {
    setError(null);
    if (!email.includes('@')) {
      setError('Enter the email address you registered with.');
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    setBusy(true);
    const res = await signIn(email, password);
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    if (res.data !== 'volunteer') {
      await useAppStore.getState().adminLogout();
      setError('That account is not a volunteer account. Use the citizen or admin sign-in instead.');
      return;
    }
    pushToast('Welcome back.', 'success');
    navigate('/volunteer/home', { replace: true });
  };

  const doRegister = async () => {
    setError(null);
    if (fullName.trim().length < 2) {
      setError('Enter your full name.');
      return;
    }
    if (!regEmail.includes('@')) {
      setError('Enter a valid email address.');
      return;
    }
    if (regPassword.length < 8) {
      setError('Choose a password of at least 8 characters.');
      return;
    }
    if (!dob || age === null) {
      setError('Enter your date of birth.');
      return;
    }
    if (age < 16 || age > 100) {
      setError('Volunteers must be at least 16 years old.');
      return;
    }
    if (accountType === 'adult' && age < 18) {
      setError('Under-18 volunteers must register as student volunteers.');
      return;
    }
    if (needsInstitution && !institutionId) {
      setError('Select your school, college or community institution.');
      return;
    }
    if (isMinor) {
      if (!guardianConsent) {
        setError('A parent or guardian must give consent for volunteers under 18.');
        return;
      }
      if (guardianContact.trim().length < 6) {
        setError('Add a guardian name and contact number.');
        return;
      }
    }
    const normalizedPhone = normalizePhone(phone);
    if (normalizedPhone && !PHONE_RE.test(normalizedPhone)) {
      setError('Enter the phone number as +91XXXXXXXXXX (or leave it blank).');
      return;
    }
    setBusy(true);
    const res = await registerVolunteer({
      fullName,
      email: regEmail,
      password: regPassword,
      phone: normalizedPhone,
      preferredLanguage: 'en',
      volunteerType: accountType,
      dateOfBirth: dob,
      institutionId: institutionId || null,
      guardianConsent: isMinor ? guardianConsent : false,
      guardianContact: isMinor ? guardianContact.trim() : undefined,
      city,
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    pushToast('Volunteer account created. Next: verify your identity.', 'success');
    navigate('/volunteer/verification', { replace: true });
  };

  return (
    <AuthLayout
      tone="volunteer"
      aside={
        <>
          <div className="auth__aside-top">
            <Logo tone="light" />
            <span className="auth__aside-pill">Volunteer app</span>
          </div>
          <div className="auth__aside-body">
            <span className="auth__aside-eyebrow">Spare hours, well spent</span>
            <h1>
              Somebody nearby
              <br />
              needs a hand.
            </h1>
            <p>
              Pick the requests that suit your skills and your evening. Every completed task earns points, and points
              can be redeemed for certificates.
            </p>
            <ul className="auth__points">
              <li>
                <BadgeCheck size={17} /> Students (16–17 with guardian consent) and adults both welcome
              </li>
              <li>
                <BadgeCheck size={17} /> Citizens choose their volunteer — no pressure to accept anything
              </li>
              <li>
                <BadgeCheck size={17} /> Points, badges and downloadable certificates in one place
              </li>
            </ul>
            <figure className="auth__quote">
              <blockquote>
                “I’ve helped with video calls and carried groceries up two flights. The points add up, and the
                certificate is a nice bonus.”
              </blockquote>
              <figcaption>
                <span className="avatar avatar--sm" style={{ background: '#F2A93B', color: '#13241D' }} aria-hidden>
                  AM
                </span>
                <span>
                  <b>Arjun M.</b>
                  <small>Volunteer · New Delhi</small>
                </span>
              </figcaption>
            </figure>
          </div>
          <div className="auth__aside-foot">
            <span>Parent or guardian of a student volunteer?</span>
            <a
              className="auth__text-link"
              href="#guardian-note"
              onClick={(e) => {
                e.preventDefault();
                pushToast('Under-18 volunteers need guardian consent and an institution during registration.', 'info');
              }}
            >
              How consent works <ArrowRight size={14} />
            </a>
          </div>
        </>
      }
    >
      {step === 'intro' && (
        <div className="onboard">
          <div className="onboard__head">
            <p className="eyebrow">Volunteer with HelpX</p>
            <h2>Thank you for showing up.</h2>
            <p className="onboard__lede">Three quick things to know before your first task.</p>
          </div>
          <div className="onboard__slide" key={slide}>
            <span className="onboard__slide-icon onboard__slide-icon--gold">
              <ActiveIcon size={26} strokeWidth={1.8} />
            </span>
            <span className="onboard__slide-count">
              0{slide + 1} / 0{VOLUNTEER_SLIDES.length}
            </span>
            <h3>{VOLUNTEER_SLIDES[slide].title}</h3>
            <p>{VOLUNTEER_SLIDES[slide].body}</p>
          </div>
          <div className="onboard__dots" role="tablist" aria-label="Introduction slides">
            {VOLUNTEER_SLIDES.map((s, i) => (
              <button
                key={s.title}
                type="button"
                role="tab"
                aria-selected={i === slide}
                aria-label={`Slide ${i + 1}: ${s.title}`}
                className={cn('onboard__dot', i === slide && 'is-active')}
                onClick={() => setSlide(i)}
              />
            ))}
          </div>
          <div className="onboard__actions">
            {slide > 0 ? (
              <Button variant="ghost" leftIcon={<ArrowLeft size={16} />} onClick={() => setSlide((s) => s - 1)}>
                Back
              </Button>
            ) : (
              <span />
            )}
            {slide < VOLUNTEER_SLIDES.length - 1 ? (
              <Button rightIcon={<ArrowRight size={16} />} onClick={() => setSlide((s) => s + 1)}>
                Next
              </Button>
            ) : (
              <Button size="lg" rightIcon={<ArrowRight size={17} />} onClick={() => { setMode('signin'); setStep('account'); setError(null); }}>
                Continue
              </Button>
            )}
          </div>
          <p className="onboard__small">
            {signedIn ? (
              <>
                You’re already signed in on this device as <b>{name || 'a volunteer'}</b>.{' '}
                <Link to="/volunteer/home" className="text-link">
                  Go to your home
                </Link>
              </>
            ) : (
              'Volunteers must be 18+ (adults) or 16–17 with guardian consent (students). Emergency SOS response is limited to verified adult volunteers who opt in.'
            )}
          </p>
        </div>
      )}

      {step === 'account' && (
        <div className="onboard">
          <button type="button" className="auth__step-back" onClick={() => { setStep('intro'); setError(null); }}>
            <ArrowLeft size={15} /> Back
          </button>
          <div className="onboard__head">
            <p className="eyebrow">Volunteer account</p>
            <h2>{mode === 'signin' ? 'Welcome back.' : 'How would you like to volunteer?'}</h2>
            <p className="onboard__lede">
              {mode === 'signin'
                ? 'Sign in with the email and password you registered with.'
                : 'Choose the option that matches your age and enrolment. It decides which documents you upload for verification.'}
            </p>
          </div>

          <SemanticModeTabs mode={mode} setMode={(v) => { setMode(v); setError(null); }} />

          {mode === 'signin' ? (
            <form
              className="onboard__form"
              onSubmit={(e) => {
                e.preventDefault();
                void doSignIn();
              }}
            >
              <Field label="Email">
                <Input
                  type="email"
                  autoComplete="username"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </Field>
              <Field label="Password">
                <Input
                  type="password"
                  autoComplete="current-password"
                  placeholder="Your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              {error && <p className="field__error">{error}</p>}
              <Button type="submit" size="lg" block loading={busy} rightIcon={!busy ? <ArrowRight size={17} /> : undefined}>
                {busy ? 'Signing in…' : 'Sign in'}
              </Button>
            </form>
          ) : (
            <>
              <div className="choice-cards" role="radiogroup" aria-label="Volunteer type">
                <button
                  type="button"
                  role="radio"
                  aria-checked={accountType === 'adult'}
                  className={cn('choice-card', accountType === 'adult' && 'is-selected')}
                  onClick={() => setAccountType('adult')}
                >
                  <span className="choice-card__icon">
                    <UserRound size={22} />
                  </span>
                  <span className="choice-card__copy">
                    <b>Adult volunteer</b>
                    <small>18 or older. Eligible for everyday requests and, if you opt in, nearby SOS alerts.</small>
                  </span>
                  <span className="choice-card__check">{accountType === 'adult' && <Check size={14} strokeWidth={3} />}</span>
                </button>
                <button
                  type="button"
                  role="radio"
                  aria-checked={accountType === 'student'}
                  className={cn('choice-card', accountType === 'student' && 'is-selected')}
                  onClick={() => setAccountType('student')}
                >
                  <span className="choice-card__icon choice-card__icon--gold">
                    <Sparkles size={22} />
                  </span>
                  <span className="choice-card__copy">
                    <b>Student volunteer</b>
                    <small>16+ and in full-time education. College ID and, if under 18, guardian consent. Everyday requests only — no SOS.</small>
                  </span>
                  <span className="choice-card__check">{accountType === 'student' && <Check size={14} strokeWidth={3} />}</span>
                </button>
              </div>

              <form
                className="onboard__form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void doRegister();
                }}
              >
                <Field label="Full name">
                  <Input autoComplete="name" placeholder="e.g. Arjun Mehta" value={fullName} onChange={(e) => setFullName(e.target.value)} />
                </Field>
                <Field label="Email">
                  <Input type="email" autoComplete="email" placeholder="you@example.com" value={regEmail} onChange={(e) => setRegEmail(e.target.value)} />
                </Field>
                <Field label="Password" hint="At least 8 characters.">
                  <Input type="password" autoComplete="new-password" value={regPassword} onChange={(e) => setRegPassword(e.target.value)} />
                </Field>
                <Field label="Date of birth" hint="Adults must be 18+. 16–17 year olds register as students with guardian consent.">
                  <Input type="date" value={dob} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDob(e.target.value)} />
                </Field>
                <Field
                  label="Institution"
                  optional={!needsInstitution}
                  hint={needsInstitution ? 'Required for student volunteers and under-18s.' : 'Optional for adult volunteers.'}
                >
                  <Select value={institutionId} onChange={(e) => setInstitutionId(e.target.value)}>
                    <option value="">{needsInstitution ? 'Select your institution…' : 'Not affiliated'}</option>
                    {institutions.map((inst) => (
                      <option key={inst.id} value={inst.id}>
                        {inst.name}
                        {inst.city ? ` — ${inst.city}` : ''}
                      </option>
                    ))}
                  </Select>
                </Field>
                {institutions.length === 0 && (
                  <p className="onboard__small">Loading institutions… If none appear, check that the HelpX API is running.</p>
                )}
                <Field label="Mobile number" optional hint="International format, e.g. +919810055447. Shown to a citizen only after they confirm you.">
                  <Input type="tel" autoComplete="tel" placeholder="+919810055447" value={phone} onChange={(e) => setPhone(e.target.value)} />
                </Field>
                <Field label="City">
                  <Input value={city} onChange={(e) => setCity(e.target.value)} />
                </Field>
                {isMinor && (
                  <>
                    <Field label="Guardian name and contact" hint="Required because you are under 18.">
                      <Input
                        placeholder="e.g. Sunita Mehta · +919810099001"
                        value={guardianContact}
                        onChange={(e) => setGuardianContact(e.target.value)}
                      />
                    </Field>
                    <label className="checkbox-row" style={{ display: 'flex', gap: 10, alignItems: 'flex-start', fontSize: 14 }}>
                      <input type="checkbox" checked={guardianConsent} onChange={(e) => setGuardianConsent(e.target.checked)} />
                      <span>My parent or guardian consents to me volunteering with HelpX.</span>
                    </label>
                  </>
                )}
                {error && <p className="field__error">{error}</p>}
                <Button type="submit" size="lg" block loading={busy} rightIcon={!busy ? <ArrowRight size={17} /> : undefined}>
                  {busy ? 'Creating account…' : `Create ${accountType === 'adult' ? 'adult' : 'student'} account`}
                </Button>
              </form>
            </>
          )}

          <div className="onboard__demo-hint">
            <KeyRound size={16} />
            <div>
              <b>Seeded demo accounts</b>
              <span>
                Volunteers: volunteer01@helpx.dev … volunteer31@helpx.dev · password <b>helpx-demo-123</b>
              </span>
            </div>
          </div>
        </div>
      )}
    </AuthLayout>
  );
}

function SemanticModeTabs({ mode, setMode }: { mode: 'signin' | 'register'; setMode: (v: 'signin' | 'register') => void }) {
  return (
    <Segmented
      ariaLabel="Volunteer account"
      value={mode}
      onChange={setMode}
      options={[
        { value: 'signin', label: 'Sign in' },
        { value: 'register', label: 'Create account' },
      ]}
    />
  );
}

/* ─────────────────────────── Admin login ─────────────────────────── */

export function AdminLogin() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);
  const signIn = useAppStore((s) => s.signIn);
  const [email, setEmail] = useState('admin@helpx.org');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const canSubmit = useMemo(() => email.trim().includes('@') && password.length > 0, [email, password]);

  const submit = async () => {
    setError(null);
    if (!email.includes('@')) {
      setError('Enter the admin email address.');
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    setBusy(true);
    const res = await signIn(email, password);
    setBusy(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    if (res.data !== 'admin') {
      await useAppStore.getState().adminLogout();
      setError('This sign-in is for HelpX admin accounts only.');
      return;
    }
    pushToast('Signed in to the operations console.', 'success');
    navigate('/admin', { replace: true });
  };

  return (
    <div className="admin-login">
      <div className="admin-login__panel">
        <Link to="/" className="admin-login__back">
          <ChevronLeft size={15} /> Back to HelpX
        </Link>
        <div className="admin-login__brand">
          <Logo />
          <span className="admin-login__divider" />
          <span className="admin-login__product">Operations console</span>
        </div>
        <div className="admin-login__head">
          <p className="eyebrow">Admin access only</p>
          <h1>Sign in to the console</h1>
          <p>
            Verification queue, SOS monitor, safety reports and platform settings — kept separate from the citizen
            and volunteer apps.
          </p>
        </div>
        <form
          className="admin-login__form"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <Field label="Work email" htmlFor="admin-email">
            <div className="input-wrap">
              <MessageSquareText size={16} className="input-wrap__icon" />
              <Input
                id="admin-email"
                type="email"
                autoComplete="username"
                className="input--with-icon"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
          </Field>
          <Field label="Password" htmlFor="admin-password" error={error}>
            <div className="input-wrap">
              <Lock size={16} className="input-wrap__icon" />
              <Input
                id="admin-password"
                type="password"
                autoComplete="current-password"
                className="input--with-icon"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
          </Field>
          <Button type="submit" variant="dark" size="lg" block loading={busy} disabled={!canSubmit && !busy} rightIcon={!busy ? <ArrowRight size={17} /> : undefined}>
            {busy ? 'Signing in…' : 'Sign in to console'}
          </Button>
        </form>
        <div className="admin-login__demo">
          <KeyRound size={16} />
          <div>
            <b>Seeded admin accounts</b>
            <span>
              admin@helpx.org · ops@helpx.org · safety@helpx.org — password <b>helpx-demo-123</b>. New admins are
              created by operators with the backend CLI.
            </span>
          </div>
        </div>
        <div className="admin-login__security">
          <ShieldCheck size={15} /> Access is checked by the backend on every admin request and sensitive actions are
          audit-logged.
        </div>
      </div>
      <aside className="admin-login__aside">
        <div className="admin-login__aside-top">
          <span className="admin-login__aside-pill">
            <span className="live-dot live-dot--coral" /> Operations console
          </span>
          <span className="admin-login__aside-date">New Delhi</span>
        </div>
        <div className="admin-login__aside-copy">
          <h2>
            Calm hands on
            <br />
            the wheel.
          </h2>
          <p>
            Everything an operations lead needs to keep a neighbourhood network safe, fair and kind.
          </p>
        </div>
        <ul className="admin-login__stats">
          <li>
            <b>Human</b>
            <span>verification decisions</span>
          </li>
          <li>
            <b>112</b>
            <span>official emergency number shown</span>
          </li>
          <li>
            <b>Audit</b>
            <span>log of sensitive actions</span>
          </li>
        </ul>
        <div className="admin-login__aside-foot">
          <Lock size={14} /> Admin accounts are provisioned separately from public sign-up
        </div>
      </aside>
    </div>
  );
}
