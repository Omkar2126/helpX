import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BrainCircuit,
  Check,
  CheckCircle2,
  Clock,
  Info,
  Lightbulb,
  Lock,
  MapPin,
  PhoneCall,
  Send,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Sparkles,
  Wand2,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { CATEGORIES, PRIORITY_META, PRIORITY_ORDER, getCategory } from '../../data/catalog';
import { classifyRules, draftTitle, emergencyLabel } from '../../lib/ai';
import { Button, EmptyState, Field, InlineNotice, Segmented, Select } from '../../components/ui';
import { CategoryGlyph, PriorityBadge } from '../../components/glyphs';
import { cn, formatDate } from '../../lib/utils';
import type { CategoryId, Priority } from '../../types';

export function CitizenAiReview() {
  const navigate = useNavigate();
  const pushToast = useToastStore((s) => s.push);
  const draft = useAppStore((s) => s.draft);
  const saveDraft = useAppStore((s) => s.saveDraft);
  const patchDraft = useAppStore((s) => s.patchDraft);
  const createRequestFromDraft = useAppStore((s) => s.createRequestFromDraft);
  const setPendingSos = useAppStore((s) => s.setPendingSos);

  const suggestion = useMemo(() => (draft ? draft.ai ?? classifyRules(draft.category, draft.description) : null), [draft]);

  const [analyzing, setAnalyzing] = useState(true);
  const [category, setCategory] = useState<CategoryId>(draft?.category ?? 'other');
  const [priority, setPriority] = useState<Priority>(draft?.priority ?? suggestion?.priority ?? 'low');
  const [title, setTitle] = useState(draft?.title ?? '');
  const [posting, setPosting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => setAnalyzing(false), 1500);
    return () => window.clearTimeout(t);
  }, []);

  useEffect(() => {
    if (!draft || !suggestion) return;
    if (!draft.ai) patchDraft({ ai: suggestion });
    if (!draft.title) setTitle(draftTitle(suggestion.category, draft.description));
    if (!draft.priority) setPriority(suggestion.priority);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!draft || !suggestion) {
    return (
      <div className="page-stack">
        <EmptyState
          icon={<Wand2 size={26} />}
          title="No request in progress"
          body="Start with a short description and we’ll suggest the category and priority."
          action={
            <Button leftIcon={<ArrowLeft size={16} />} onClick={() => navigate('/citizen/requests/new')}>
              Start a request
            </Button>
          }
        />
      </div>
    );
  }

  /* ── Emergency: never allow matching ── */
  if (suggestion.emergency) {
    const sosCat = suggestion.sosCategory ?? 'medical';
    return (
      <div className="page-stack">
        <div className="emergency-screen">
          <span className="emergency-screen__icon">
            <Siren size={38} strokeWidth={1.9} />
          </span>
          <p className="eyebrow eyebrow--coral">SOS only · not sent to matching</p>
          <h1>{emergencyLabel(sosCat)} detected.</h1>
          <p className="emergency-screen__lede">
            {suggestion.summary} Volunteers can’t bring an ambulance, so this request can’t be posted to the matching
            feed.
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
                <b>HelpX does not contact emergency services for you.</b> An admin can log a call, but only you can
                dial 112.
              </p>
            </div>
          </div>
          <div className="emergency-screen__actions">
            <Button
              variant="danger"
              size="lg"
              leftIcon={<Siren size={18} />}
              onClick={() => {
                setPendingSos(sosCat, draft.description);
                navigate('/citizen/sos');
              }}
            >
              Continue to SOS with Call 112
            </Button>
            <Button
              variant="ghost"
              size="lg"
              leftIcon={<ArrowLeft size={17} />}
              onClick={() => navigate('/citizen/requests/new')}
            >
              Edit my description
            </Button>
          </div>
        </div>
      </div>
    );
  }

  const def = getCategory(category);
  const currentSuggestion = category === suggestion.category ? suggestion : classifyRules(category, draft.description);
  const floor = PRIORITY_ORDER[def.minPriority];
  const floorLabel = PRIORITY_META[def.minPriority].label;
  const chosen = priority;

  const priorityMeta: Record<Priority, { label: string; hint: string; icon: typeof Clock }> = {
    low: { label: 'Low', hint: 'Flexible timing', icon: Clock },
    medium: { label: 'Medium', hint: 'Today if possible', icon: Clock },
    high: { label: 'High', hint: 'Urgent, same-day', icon: AlertTriangle },
  };

  const chooseCategory = (next: CategoryId) => {
    setCategory(next);
    const fresh = classifyRules(next, draft.description);
    const nextFloor = PRIORITY_ORDER[getCategory(next).minPriority];
    setPriority(PRIORITY_ORDER[priority] < nextFloor ? getCategory(next).minPriority : priority);
    patchDraft({ category: next, ai: fresh, priority: PRIORITY_ORDER[priority] < nextFloor ? getCategory(next).minPriority : priority });
  };

  const choosePriority = (next: Priority) => {
    if (PRIORITY_ORDER[next] < floor) {
      pushToast(`${def.short} starts at ${floorLabel} priority — choose ${floorLabel} or higher.`, 'info');
      return;
    }
    setPriority(next);
    patchDraft({ priority: next });
  };

  const post = () => {
    if (title.trim().length < 3) {
      setError('Give your request a short title so volunteers can spot it quickly.');
      return;
    }
    if (PRIORITY_ORDER[priority] < floor) {
      setError(`The lowest priority for this category is ${floorLabel}.`);
      return;
    }
    setError(null);
    setPosting(true);
    saveDraft({
      ...draft,
      category,
      priority,
      title: title.trim(),
      ai: currentSuggestion,
      skills: currentSuggestion.skills,
      urgency: currentSuggestion.urgency,
      photoProofConsent: draft.photoProofConsent ?? false,
    });
    window.setTimeout(async () => {
      // Read the just-saved draft directly from the store to avoid a stale closure.
      const res = await useAppStore.getState().createRequestFromDraft();
      setPosting(false);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      pushToast('Request posted. Looking for verified volunteers nearby…', 'success');
      navigate(`/citizen/requests/${res.data}/offers?new=1`);
    }, 450);
  };

  const dateLabel = draft.when === 'now' ? 'As soon as possible' : draft.scheduledAt ? formatDate(draft.scheduledAt) + ' · ' + new Date(draft.scheduledAt).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' }) : 'Scheduled';

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <button type="button" className="back-link" onClick={() => navigate('/citizen/requests/new')}>
            <ArrowLeft size={15} /> Edit request
          </button>
          <h1 className="page-title">HelpX AI review</h1>
          <p className="page-lede">
            A suggestion — never a decision. You can change the category, priority and title before posting.
          </p>
        </div>
        <span className="pill pill--violet pill--lg">
          <Sparkles size={15} /> AI assisted · you decide
        </span>
      </header>

      {analyzing ? (
        <section className="ai-loading card">
          <div className="ai-loading__orb">
            <BrainCircuit size={30} />
            <span className="ai-loading__ring ai-loading__ring--one" />
            <span className="ai-loading__ring ai-loading__ring--two" />
          </div>
          <h2>Reading your request like a careful neighbour…</h2>
          <ul className="ai-loading__steps">
            <li className="is-done">
              <CheckCircle2 size={16} /> Checking for anything urgent or emergency-related
            </li>
            <li className="is-done">
              <CheckCircle2 size={16} /> Choosing the closest category
            </li>
            <li className="is-active">
              <span className="spinner" style={{ width: 16, height: 16 }} /> Suggesting priority and useful skills
            </li>
          </ul>
          <p className="ai-loading__note">
            <ShieldCheck size={14} /> Rule-based demo classifier running in your browser. The production backend uses
            the same advisory contract at <code>POST /api/v1/ai/classify</code>.
          </p>
        </section>
      ) : (
        <div className="airev-grid">
          <div className="airev-main">
            <section className="card ai-card">
              <div className="ai-card__head">
                <span className="ai-card__badge">
                  <Sparkles size={18} />
                </span>
                <div>
                  <p className="eyebrow">What we noticed</p>
                  <h2 className="card__title">
                    This reads like <span className="ai-card__hl">{def.label.toLowerCase()}</span>
                  </h2>
                </div>
                <div className="ai-confidence" aria-label={`Confidence ${Math.round(currentSuggestion.confidence * 100)} percent`}>
                  <svg viewBox="0 0 44 44" width="54" height="54">
                    <circle cx="22" cy="22" r="18" className="ai-confidence__track" />
                    <circle
                      cx="22"
                      cy="22"
                      r="18"
                      className="ai-confidence__bar"
                      strokeDasharray={`${currentSuggestion.confidence * 113} 113`}
                    />
                  </svg>
                  <div>
                    <b>{Math.round(currentSuggestion.confidence * 100)}%</b>
                    <small>confidence</small>
                  </div>
                </div>
              </div>
              <p className="ai-card__summary">{currentSuggestion.summary}</p>

              <div className="ai-insight-grid">
                <div className="ai-insight">
                  <span className="ai-insight__label">
                    <Lightbulb size={14} /> Risks we noticed
                  </span>
                  <div className="tag-wrap">
                    {currentSuggestion.risks.map((r) => (
                      <span key={r} className="tag tag--neutral">
                        {r}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="ai-insight">
                  <span className="ai-insight__label">
                    <Sparkles size={14} /> Skills that will help
                  </span>
                  <div className="tag-wrap">
                    {currentSuggestion.skills.map((s) => (
                      <span key={s} className="skill-chip">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className={cn('ai-safety', currentSuggestion.professionalAssistance && 'is-warn')}>
                {currentSuggestion.professionalAssistance ? <ShieldAlert size={18} /> : <ShieldCheck size={18} />}
                <p>{currentSuggestion.safetyNote}</p>
              </div>
            </section>

            <section className="card">
              <div className="card__head">
                <div>
                  <p className="eyebrow">You’re in charge</p>
                  <h2 className="card__title">Adjust the suggestion</h2>
                  <p className="card__sub">Anything you change is saved to your draft immediately.</p>
                </div>
              </div>

              <Field label="Request title" htmlFor="ai-title" hint="Shown on the volunteer feed along with your area and description." error={error && title.trim().length < 3 ? error : undefined}>
                <input
                  id="ai-title"
                  className="input"
                  value={title}
                  maxLength={70}
                  onChange={(e) => {
                    setTitle(e.target.value);
                    setError(null);
                  }}
                  placeholder="What do you need help with?"
                />
              </Field>

              <div className="airev-two">
                <Field
                  label="Category"
                  hint={
                    category !== suggestion.category
                      ? `AI originally suggested ${getCategory(suggestion.category).label}.`
                      : 'AI matched this from your words. Change it if something else fits better.'
                  }
                >
                  <Select value={category} onChange={(e) => chooseCategory(e.target.value as CategoryId)}>
                    {CATEGORIES.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label} · starts at {PRIORITY_META[c.minPriority].label}
                      </option>
                    ))}
                  </Select>
                </Field>

                <div className="field">
                  <div className="field__top">
                    <span className="field__label">Priority</span>
                    <span className="field__optional">Required</span>
                  </div>
                  <div className="priority-picker" role="radiogroup" aria-label="Priority">
                    {(['low', 'medium', 'high'] as Priority[]).map((p) => {
                      const Icon = priorityMeta[p].icon;
                      const locked = PRIORITY_ORDER[p] < floor;
                      return (
                        <button
                          key={p}
                          type="button"
                          role="radio"
                          aria-checked={chosen === p}
                          disabled={locked}
                          className={cn('priority-opt', `priority-opt--${p}`, chosen === p && 'is-selected', locked && 'is-locked')}
                          onClick={() => choosePriority(p)}
                        >
                          <Icon size={16} />
                          <span>
                            <b>{priorityMeta[p].label}</b>
                            <small>{locked ? `Min. ${floorLabel}` : priorityMeta[p].hint}</small>
                          </span>
                          {chosen === p && (
                            <span className="priority-opt__check">
                              <Check size={13} strokeWidth={3} />
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                  <p className="field__hint">
                    {getCategory(category).minPriority !== 'low'
                      ? `${def.short} starts at ${floorLabel} priority, so lower options are locked. `
                      : 'You can pick any level. '}
                    {chosen !== currentSuggestion.priority
                      ? `AI suggested ${PRIORITY_META[currentSuggestion.priority].label}; yours is set to ${PRIORITY_META[chosen].label}.`
                      : `Matches the AI suggestion (${PRIORITY_META[currentSuggestion.priority].label}).`}
                  </p>
                </div>
              </div>

              <div className="airev-preview">
                <span className="airev-preview__label">Volunteers will see</span>
                <div className="feed-preview">
                  <div className="feed-preview__top">
                    <CategoryGlyph category={category} size="md" />
                    <div>
                      <span className="feed-preview__kicker">
                        {def.label} · {dateLabel}
                      </span>
                      <b>{title.trim() || draftTitle(category, draft.description)}</b>
                    </div>
                    <PriorityBadge priority={chosen} />
                  </div>
                  <p>{draft.description}</p>
                  <div className="feed-preview__meta">
                    <span>
                      <MapPin size={13} /> {draft.area}, New Delhi · approx.
                    </span>
                    <span>
                      <Lock size={13} /> Ananya S. · exact address hidden
                    </span>
                  </div>
                </div>
              </div>

              {error && title.trim().length >= 3 && (
                <InlineNotice tone="danger" icon={<AlertTriangle size={17} />}>
                  {error}
                </InlineNotice>
              )}

              {category === 'medical_emergency' || classifyRules(category, draft.description).emergency ? (
                <InlineNotice tone="danger" icon={<Siren size={17} />} title="This looks like an emergency">
                  Medical emergencies are never posted for matching.{' '}
                  <button
                    type="button"
                    className="text-link"
                    onClick={() => {
                      setPendingSos(currentSuggestion.sosCategory ?? 'medical', draft.description);
                      navigate('/citizen/sos');
                    }}
                  >
                    Go to SOS &amp; Call 112
                  </button>
                </InlineNotice>
              ) : null}

              <div className="wizard-foot wizard-foot--inside">
                <Button variant="ghost" size="lg" leftIcon={<ArrowLeft size={17} />} onClick={() => navigate('/citizen/requests/new')}>
                  Edit steps
                </Button>
                <Button size="lg" leftIcon={<Send size={17} />} loading={posting} onClick={post} disabled={category === 'medical_emergency'}>
                  {posting ? 'Posting…' : 'Post request & find volunteers'}
                </Button>
              </div>
            </section>
          </div>

          <aside className="airev-side">
            <section className="card card--tinted">
              <h3 className="card__title">Your request at a glance</h3>
              <dl className="review-dl">
                <div>
                  <dt>When</dt>
                  <dd>{dateLabel}</dd>
                </div>
                <div>
                  <dt>Where</dt>
                  <dd>
                    <MapPin size={14} /> {draft.area}
                    <small>{draft.address || 'Address to be added'}</small>
                  </dd>
                </div>
                <div>
                  <dt>Photo proof</dt>
                  <dd>{draft.photoProofConsent ? 'Allowed · no faces' : 'Not allowed · note only'}</dd>
                </div>
                <div>
                  <dt>Priority</dt>
                  <dd>
                    <PriorityBadge priority={chosen} />
                  </dd>
                </div>
              </dl>
              <button type="button" className="text-link text-link--sm" onClick={() => navigate('/citizen/requests/new')}>
                Edit these details <ArrowRight size={14} />
              </button>
            </section>

            <section className="card">
              <h3 className="card__title">What happens after you post</h3>
              <ol className="journey-list journey-list--compact">
                <li>
                  <span>1</span>
                  <div>
                    <b>Nearby volunteers see it</b>
                    <small>Only your first name and Lodhi Colony area.</small>
                  </div>
                </li>
                <li>
                  <span>2</span>
                  <div>
                    <b>Interested volunteers appear</b>
                    <small>Ranked by skills, distance and ratings — AI ranks, never chooses.</small>
                  </div>
                </li>
                <li>
                  <span>3</span>
                  <div>
                    <b>You confirm someone</b>
                    <small>Exact address and phone number unlock for that one person.</small>
                  </div>
                </li>
              </ol>
            </section>

            <InlineNotice tone="warning" icon={<AlertTriangle size={17} />} title="If anything changes">
              If someone is in immediate danger or it becomes a medical emergency, stop and call 112. Open SOS from the
              top of the app to alert nearby adult volunteers too.
            </InlineNotice>
          </aside>
        </div>
      )}
    </div>
  );
}
