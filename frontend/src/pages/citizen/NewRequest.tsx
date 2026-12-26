import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Clock,
  HeartPulse,
  Info,
  Lock,
  MapPin,
  PhoneCall,
  ShieldCheck,
  Siren,
  Sparkles,
  TextQuote,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { AREAS, CATEGORIES, PRIORITY_META, getCategory } from '../../data/catalog';
import { classifyRules, emergencyLabel } from '../../lib/ai';
import { Button, Field, InlineNotice, Textarea } from '../../components/ui';
import { CategoryGlyph } from '../../components/glyphs';
import { LocationPicker } from '../../components/MapPicker';
import { cn } from '../../lib/utils';
import type { CategoryId, RequestDraft } from '../../types';

const QUICK_STARTERS: { label: string; category: CategoryId; starter: string }[] = [
  {
    label: 'Groceries are too heavy to carry',
    category: 'grocery_household',
    starter: 'I need help carrying groceries up to my flat. ',
  },
  {
    label: 'A device or app isn’t working',
    category: 'digital_literacy',
    starter: 'I need help with my phone or tablet. ',
  },
  {
    label: 'I’d like company on a walk',
    category: 'safe_accompaniment',
    starter: 'I would like someone to walk with me to ',
  },
  {
    label: 'A small thing needs fixing at home',
    category: 'daily_assistance',
    starter: 'Something small at home needs fixing: ',
  },
  {
    label: 'Help with homework or reading',
    category: 'educational_support',
    starter: 'I’m looking for help with ',
  },
  {
    label: 'Something for my parents or a senior',
    category: 'elderly_assistance',
    starter: 'My parent needs a hand with ',
  },
];

function defaultDraft(): RequestDraft {
  return {
    category: 'grocery_household',
    description: '',
    when: 'now',
    scheduledAt: '',
    area: 'Lodhi Colony',
    address: '',
    lat: AREAS[0].lat,
    lng: AREAS[0].lng,
  };
}

const STEP_META = [
  { n: 1, label: 'Describe it' },
  { n: 2, label: 'When & where' },
  { n: 3, label: 'Check & review' },
];

export function CitizenNewRequest() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);
  const existing = useAppStore((s) => s.draft);
  const saveDraft = useAppStore((s) => s.saveDraft);
  const setPendingSos = useAppStore((s) => s.setPendingSos);

  // A completed draft should not reopen as a fresh form, unless it was only partially filled.
  const initial = useMemo<RequestDraft>(() => {
    if (existing && !existing.ai && existing.description.length < 400) return existing;
    return defaultDraft();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const [step, setStep] = useState(1);
  const [category, setCategory] = useState<CategoryId>(initial.category);
  const [description, setDescription] = useState(initial.description);
  const [when, setWhen] = useState<'now' | 'scheduled'>(initial.when);
  const [scheduledAt, setScheduledAt] = useState(initial.scheduledAt);
  const [area, setArea] = useState(initial.area);
  const [address, setAddress] = useState(initial.address);
  const [lat, setLat] = useState(initial.lat);
  const [lng, setLng] = useState(initial.lng);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [showEmergency, setShowEmergency] = useState(false);
  const topRef = useRef<HTMLDivElement>(null);

  const live = useMemo(() => classifyRules(category, description), [category, description]);

  useEffect(() => {
    if (live.emergency && !showEmergency) {
      setShowEmergency(true);
    }
  }, [live.emergency, showEmergency]);

  const goStep = (n: number) => {
    setStep(n);
    window.setTimeout(() => topRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 10);
  };

  const patch = (p: Partial<RequestDraft>) => {
    // persist on each meaningful change
    saveDraft({
      category,
      description,
      when,
      scheduledAt,
      area,
      address,
      lat,
      lng,
      ...p,
    });
  };

  const continueFrom1 = () => {
    const next: Record<string, string> = {};
    if (description.trim().length < 15) next.description = 'Tell us a little more — at least 15 characters helps volunteers understand.';
    setErrors(next);
    if (Object.keys(next).length) return;
    patch({});
    goStep(2);
  };

  const continueFrom2 = () => {
    const next: Record<string, string> = {};
    if (when === 'scheduled' && !scheduledAt) next.scheduledAt = 'Pick a date and time, or switch to “As soon as possible”.';
    if (address.trim().length < 4) next.address = 'Add a flat, house number or a landmark so a confirmed volunteer can find you.';
    setErrors(next);
    if (Object.keys(next).length) return;
    patch({});
    goStep(3);
  };

  const submitToReview = () => {
    const suggestion = classifyRules(category, description);
    if (suggestion.emergency) {
      setShowEmergency(true);
      return;
    }
    saveDraft({
      category,
      description: description.trim(),
      when,
      scheduledAt: when === 'scheduled' ? scheduledAt : '',
      area,
      address: address.trim(),
      lat,
      lng,
    });
    navigate('/citizen/requests/new/review');
  };

  const routeToSos = () => {
    const cat = live.sosCategory ?? 'medical';
    setPendingSos(cat, description.trim());
    pushToast('Emergency detected — taking you straight to SOS. Calling 112 is the fastest way to get help.', 'info');
    navigate('/citizen/sos');
  };

  const handleEmergencyCategory = () => {
    setCategory('medical_emergency');
    setShowEmergency(true);
  };

  if (showEmergency) {
    const sosCat = live.sosCategory ?? 'medical';
    const label = sosCat === 'medical' ? 'Medical emergency' : sosCat === 'fire' ? 'Fire or electrical hazard' : sosCat === 'personal_safety' ? 'Personal safety emergency' : emergencyLabel(sosCat);
    return (
      <div className="page-stack">
        <div ref={topRef} />
        <div className="emergency-screen">
          <div className="emergency-screen__ring" aria-hidden />
          <span className="emergency-screen__icon">
            <Siren size={38} strokeWidth={1.9} />
          </span>
          <p className="eyebrow eyebrow--coral">Stop · don’t wait for a volunteer</p>
          <h1>
            {sosCat === 'medical' ? 'This might be a medical emergency.' : `This might be a ${label.toLowerCase()}.`}
          </h1>
          <p className="emergency-screen__lede">
            {category === 'medical_emergency' || sosCat === 'medical'
              ? 'HelpX never sends medical emergencies to volunteer matching. A volunteer could take minutes to arrive — 112 can send the right help now.'
              : 'If there is immediate danger, call 112 first. Then use SOS to alert verified adult volunteers nearby.'}
          </p>

          <div className="emergency-screen__call">
            <a href="tel:112" className="emergency-call-btn">
              <span className="emergency-call-btn__icon">
                <PhoneCall size={30} />
              </span>
              <span>
                <small>Tap to call, free on any phone</small>
                <b>Call 112 now</b>
              </span>
            </a>
            <div className="emergency-screen__truth">
              <Info size={17} />
              <p>
                <b>HelpX does not contact emergency services for you.</b> No ambulance, police or fire service is
                notified automatically. Calling 112 is the only way to reach them.
              </p>
            </div>
          </div>

          <div className="emergency-screen__actions">
            <Button variant="danger" size="lg" leftIcon={<Siren size={18} />} onClick={routeToSos}>
              Continue to SOS &amp; alert nearby volunteers
            </Button>
            <Button
              variant="ghost"
              size="lg"
              leftIcon={<ArrowLeft size={17} />}
              onClick={() => {
                setShowEmergency(false);
                if (category === 'medical_emergency') setCategory('grocery_household');
              }}
            >
              This isn’t an emergency
            </Button>
          </div>

          <div className="emergency-screen__steps">
            <div>
              <span>1</span>
              <b>Call 112</b>
              <small>Ambulance, police or fire — tell them your address.</small>
            </div>
            <div>
              <span>2</span>
              <b>Raise an SOS</b>
              <small>Alert verified adult volunteers within 5 km.</small>
            </div>
            <div>
              <span>3</span>
              <b>Unlock your door if safe</b>
              <small>Stay where someone can find you.</small>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const def = getCategory(category);

  return (
    <div className="page-stack" ref={topRef}>
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/home')}>
            <ArrowLeft size={15} /> Home
          </button>
          <h1 className="page-title">Ask for a hand</h1>
          <p className="page-lede">Three short steps. You choose the volunteer and only they see your exact address.</p>
        </div>
        <ol className="stepper" aria-label="Progress">
          {STEP_META.map((s) => (
            <li key={s.n} className={cn('stepper__item', step === s.n && 'is-current', step > s.n && 'is-done')}>
              <button type="button" onClick={() => (s.n < step ? goStep(s.n) : undefined)} disabled={s.n > step}>
                <span className="stepper__num">{step > s.n ? <Check size={13} strokeWidth={3} /> : s.n}</span>
                <span>{s.label}</span>
              </button>
              {s.n < STEP_META.length && <span className="stepper__line" />}
            </li>
          ))}
        </ol>
      </header>

      <div className="newreq-grid">
        <div className="newreq-main">
          {step === 1 && (
            <>
              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">Step 1 of 3</p>
                    <h2 className="card__title">What would make things easier?</h2>
                    <p className="card__sub">Describe it the way you’d tell a neighbour. There’s no wrong way to ask.</p>
                  </div>
                </div>

                <div className="starter-row">
                  <span className="starter-row__label">
                    <TextQuote size={14} /> Start from a common one
                  </span>
                  <div className="starter-chips">
                    {QUICK_STARTERS.map((q) => (
                      <button
                        key={q.label}
                        type="button"
                        className="starter-chip"
                        onClick={() => {
                          setCategory(q.category);
                          setDescription((d) => (d.length < 20 ? q.starter : d));
                          setErrors((e) => ({ ...e, description: '' }));
                          document.getElementById('req-desc')?.focus();
                        }}
                      >
                        {q.label}
                      </button>
                    ))}
                  </div>
                </div>

                <Field
                  label="Tell us what you need"
                  htmlFor="req-desc"
                  error={errors.description}
                  hint={`${description.trim().length} characters · mentioning a day or time helps us suggest priority`}
                >
                  <Textarea
                    id="req-desc"
                    rows={5}
                    value={description}
                    placeholder="e.g. I need two bags of groceries carried up to the second floor. The lift has been out since morning and I can’t manage the stairs alone."
                    onChange={(e) => {
                      setDescription(e.target.value);
                      setErrors((er) => ({ ...er, description: '' }));
                    }}
                  />
                </Field>

                <div className="category-picker">
                  <div className="category-picker__head">
                    <span className="field__label">What kind of help is it?</span>
                    <span className="field__hint">Best guess is fine — HelpX AI can refine it.</span>
                  </div>
                  <div className="category-grid" role="radiogroup" aria-label="Request category">
                    {CATEGORIES.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        role="radio"
                        aria-checked={category === c.id}
                        className={cn('cat-option', category === c.id && 'is-selected')}
                        onClick={() => setCategory(c.id)}
                      >
                        <CategoryGlyph category={c.id} size="sm" />
                        <span className="cat-option__copy">
                          <b>{c.label}</b>
                          <small>{c.description}</small>
                        </span>
                        <span className="cat-option__check">{category === c.id && <Check size={13} strokeWidth={3} />}</span>
                      </button>
                    ))}
                  </div>
                  <button type="button" className="cat-emergency" onClick={handleEmergencyCategory}>
                    <span className="cat-emergency__icon">
                      <HeartPulse size={19} />
                    </span>
                    <span className="cat-emergency__copy">
                      <b>This is a medical emergency</b>
                      <small>Chest pain, trouble breathing, fainting or heavy bleeding? Tap here — we’ll take you straight to 112 and SOS.</small>
                    </span>
                    <Siren size={18} />
                  </button>
                </div>
              </section>

              <div className="wizard-foot">
                <span className="wizard-foot__hint">
                  <Lock size={14} /> Your description is shown only to verified volunteers nearby.
                </span>
                <Button size="lg" rightIcon={<ArrowRight size={17} />} onClick={continueFrom1}>
                  Continue
                </Button>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">Step 2 of 3</p>
                    <h2 className="card__title">When and where?</h2>
                    <p className="card__sub">Pick the timing that suits you. Your exact address is never shown on the volunteer feed.</p>
                  </div>
                </div>

                <div className="when-grid" role="radiogroup" aria-label="Timing">
                  <button
                    type="button"
                    role="radio"
                    aria-checked={when === 'now'}
                    className={cn('when-card', when === 'now' && 'is-selected')}
                    onClick={() => setWhen('now')}
                  >
                    <span className="when-card__icon">
                      <Clock size={20} />
                    </span>
                    <span>
                      <b>As soon as possible</b>
                      <small>Nearby volunteers can see it right away. Best for today.</small>
                    </span>
                    <span className="when-card__radio">{when === 'now' && <span />}</span>
                  </button>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={when === 'scheduled'}
                    className={cn('when-card', when === 'scheduled' && 'is-selected')}
                    onClick={() => setWhen('scheduled')}
                  >
                    <span className="when-card__icon when-card__icon--violet">
                      <Clock size={20} />
                    </span>
                    <span>
                      <b>Schedule for later</b>
                      <small>Choose a date and time that works for you.</small>
                    </span>
                    <span className="when-card__radio">{when === 'scheduled' && <span />}</span>
                  </button>
                </div>

                {when === 'scheduled' && (
                  <Field label="Preferred date and time" htmlFor="req-when" error={errors.scheduledAt}>
                    <input
                      id="req-when"
                      type="datetime-local"
                      className="input"
                      value={scheduledAt}
                      min={new Date(Date.now() + 30 * 60_000).toISOString().slice(0, 16)}
                      onChange={(e) => {
                        setScheduledAt(e.target.value);
                        setErrors((er) => ({ ...er, scheduledAt: '' }));
                      }}
                    />
                  </Field>
                )}

                <div className="location-block">
                  <div className="location-block__head">
                    <span className="field__label">Where should the volunteer come?</span>
                    <span className="pill pill--emerald">
                      <ShieldCheck size={13} /> Exact address hidden until you confirm
                    </span>
                  </div>
                  <LocationPicker
                    area={area}
                    address={address}
                    lat={lat}
                    lng={lng}
                    onChange={(p) => {
                      if (p.area !== undefined) setArea(p.area);
                      if (p.address !== undefined) {
                        setAddress(p.address);
                        setErrors((er) => ({ ...er, address: '' }));
                      }
                      if (p.lat !== undefined) setLat(p.lat);
                      if (p.lng !== undefined) setLng(p.lng);
                    }}
                  />
                  {errors.address && <p className="field__error">{errors.address}</p>}
                </div>
              </section>

              <div className="wizard-foot">
                <Button variant="ghost" size="lg" leftIcon={<ArrowLeft size={17} />} onClick={() => goStep(1)}>
                  Back
                </Button>
                <Button size="lg" rightIcon={<ArrowRight size={17} />} onClick={continueFrom2}>
                  Continue
                </Button>
              </div>
            </>
          )}

          {step === 3 && (
            <>
              <section className="card">
                <div className="card__head">
                  <div>
                    <p className="eyebrow">Step 3 of 3</p>
                    <h2 className="card__title">Check it over before AI review</h2>
                    <p className="card__sub">
                      HelpX AI reads your words and suggests a category and priority. You stay in charge and can change
                      both on the next screen before posting.
                    </p>
                  </div>
                </div>

                <InlineNotice tone="neutral" icon={<ShieldCheck size={17} />} title="Completion photos">
                  HelpX currently asks volunteers for at least one completion photo when they finish a task (objects,
                  places or receipts — never faces). This is a platform setting applied to every request; you can’t
                  switch it off for an individual request in the app yet.
                </InlineNotice>

                <InlineNotice tone="neutral" icon={<Info size={17} />} title="Who sees your details">
                  Before you confirm a volunteer, they see your first name and last initial, your approximate area and
                  your description. Your exact address unlocks only for the volunteer you confirm. Phone numbers are
                  never shared between citizens and volunteers.
                </InlineNotice>

                <div className="review-summary">
                  <h3>Quick check before AI review</h3>
                  <dl>
                    <div>
                      <dt>Category</dt>
                      <dd>
                        <CategoryGlyph category={category} size="sm" /> {def.label}
                      </dd>
                    </div>
                    <div>
                      <dt>When</dt>
                      <dd>
                        {when === 'now' ? 'As soon as possible' : scheduledAt ? new Date(scheduledAt).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : 'Not set'}
                      </dd>
                    </div>
                    <div>
                      <dt>Where</dt>
                      <dd>
                        <MapPin size={14} /> {area}, New Delhi · {address || 'No address yet'}
                      </dd>
                    </div>
                    <div>
                      <dt>Your address</dt>
                      <dd>Shared only with the volunteer you confirm</dd>
                    </div>
                  </dl>
                  <p className="review-summary__desc">“{description.trim() || 'No description'}”</p>
                </div>
              </section>

              <div className="wizard-foot">
                <Button variant="ghost" size="lg" leftIcon={<ArrowLeft size={17} />} onClick={() => goStep(2)}>
                  Back
                </Button>
                <Button size="lg" leftIcon={<Sparkles size={18} />} rightIcon={<ArrowRight size={17} />} onClick={submitToReview}>
                  Review with HelpX AI
                </Button>
              </div>
            </>
          )}
        </div>

        <aside className="newreq-side">
          <section className="card card--tinted">
            <h3 className="card__title">How your request travels</h3>
            <ol className="journey-list">
              <li className="is-done">
                <span>
                  <Check size={13} strokeWidth={3} />
                </span>
                <div>
                  <b>You describe it</b>
                  <small>Own words, category and timing.</small>
                </div>
              </li>
              <li className={cn(step >= 1 && 'is-done', step === 1 && 'is-current')}>
                <span>{step > 1 ? <Check size={13} strokeWidth={3} /> : 2}</span>
                <div>
                  <b>HelpX AI suggests</b>
                  <small>Category and priority — you can edit both.</small>
                </div>
              </li>
              <li className={cn(step === 2 && 'is-current')}>
                <span>3</span>
                <div>
                  <b>Volunteers raise a hand</b>
                  <small>Ranked by skills, distance and ratings.</small>
                </div>
              </li>
              <li>
                <span>4</span>
                <div>
                  <b>You confirm someone</b>
                  <small>Only then do they see your exact address.</small>
                </div>
              </li>
            </ol>
          </section>

          <section className="card newreq-side__privacy">
            <span className="newreq-side__privacy-icon">
              <Lock size={18} />
            </span>
            <h3 className="card__title">What volunteers see before you confirm</h3>
            <ul className="privacy-list">
              <li>
                <CheckCircle2 size={15} /> Your first name and last initial
              </li>
              <li>
                <CheckCircle2 size={15} /> Approximate area (e.g. “Lodhi Colony”)
              </li>
              <li>
                <CheckCircle2 size={15} /> Your description and requested timing
              </li>
              <li className="is-hidden">
                <X size={15} /> Your exact address or house number
              </li>
              <li className="is-hidden">
                <X size={15} /> Your phone number
              </li>
              <li className="is-hidden">
                <X size={15} /> Your age or ID documents
              </li>
            </ul>
          </section>

          <section className="card newreq-side__ai">
            <span className="pill pill--violet">
              <Sparkles size={13} /> HelpX AI
            </span>
            <p>
              <b>Priority never drops below the category minimum.</b> It can rise when your words suggest urgency —
              you’ll always see why, and you can change it.
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
