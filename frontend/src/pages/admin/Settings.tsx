import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Clock,
  FileCheck2,
  Gauge,
  Info,
  Mail,
  MapPin,
  Percent,
  Radio,
  RotateCcw,
  Save,
  ShieldCheck,
  Siren,
  SlidersHorizontal,
  Sparkles,
  Star,
  Camera,
  Timer,
  Users,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { useToastStore } from '../../store/useToast';
import { Button, Field, InlineNotice, Input, Modal } from '../../components/ui';
import { AdminHead } from './parts';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { PlatformSettings } from '../../types';

const DEFAULT_SETTINGS: PlatformSettings = {
  defaultMatchingRadiusKm: 10,
  maxMatchingRadiusKm: 50,
  sosRadiusKm: 5,
  requestExpiryHours: 24,
  bonusFiveStars: 5,
  bonusFourStars: 2,
  maxProofPhotos: 3,
  outboxMaxAttempts: 5,
  supportEmail: 'support@helpx.org.in',
  taskProofRequired: true,
  sosAckTimeoutSeconds: 120,
  officialEmergencyNumber: '112',
  pointsBase: 10,
  pointsDifficultyMedium: 5,
  pointsDifficultyHigh: 10,
  pointsTaskCap: 40,
  broadcastLimit: 20,
  maxActiveTasksPerVolunteer: 3,
  leaderboardMinTasks: 0,
  raw: {},
};

type NumKey =
  | 'defaultMatchingRadiusKm'
  | 'maxMatchingRadiusKm'
  | 'sosRadiusKm'
  | 'requestExpiryHours'
  | 'bonusFiveStars'
  | 'bonusFourStars'
  | 'maxProofPhotos'
  | 'outboxMaxAttempts'
  | 'sosAckTimeoutSeconds'
  | 'pointsBase'
  | 'pointsDifficultyMedium'
  | 'pointsDifficultyHigh'
  | 'pointsTaskCap'
  | 'broadcastLimit'
  | 'maxActiveTasksPerVolunteer'
  | 'leaderboardMinTasks';

const FIELD_LABELS: Record<keyof PlatformSettings, string> = {
  defaultMatchingRadiusKm: 'Default matching radius',
  maxMatchingRadiusKm: 'Maximum matching radius',
  sosRadiusKm: 'SOS alert radius',
  requestExpiryHours: 'Request expiry',
  bonusFiveStars: '5-star bonus',
  bonusFourStars: '4-star bonus',
  maxProofPhotos: 'Max proof photos',
  outboxMaxAttempts: 'Notification retry limit',
  supportEmail: 'Support email',
  taskProofRequired: 'Require task proof',
  sosAckTimeoutSeconds: 'SOS acknowledgement timeout',
  officialEmergencyNumber: 'Official emergency number',
  pointsBase: 'Base points per task',
  pointsDifficultyMedium: 'Medium difficulty bonus',
  pointsDifficultyHigh: 'High difficulty bonus',
  pointsTaskCap: 'Points cap per task',
  broadcastLimit: 'Request broadcast limit',
  maxActiveTasksPerVolunteer: 'Max active tasks per volunteer',
  leaderboardMinTasks: 'Leaderboard minimum tasks',
  raw: 'Raw settings',
};

function validate(form: PlatformSettings): Partial<Record<keyof PlatformSettings, string>> {
  const errs: Partial<Record<keyof PlatformSettings, string>> = {};
  const int = (v: number) => Number.isFinite(v) && Number.isInteger(v);
  if (!int(form.defaultMatchingRadiusKm) || form.defaultMatchingRadiusKm < 1 || form.defaultMatchingRadiusKm > 50)
    errs.defaultMatchingRadiusKm = 'Enter a whole number from 1 to 50 km.';
  if (!int(form.maxMatchingRadiusKm) || form.maxMatchingRadiusKm < 1 || form.maxMatchingRadiusKm > 100)
    errs.maxMatchingRadiusKm = 'Enter a whole number from 1 to 100 km.';
  else if (form.maxMatchingRadiusKm < form.defaultMatchingRadiusKm)
    errs.maxMatchingRadiusKm = 'The maximum must be at least the default radius.';
  if (!int(form.sosRadiusKm) || form.sosRadiusKm < 1 || form.sosRadiusKm > 25)
    errs.sosRadiusKm = 'Enter a whole number from 1 to 25 km.';
  if (!int(form.requestExpiryHours) || form.requestExpiryHours < 1 || form.requestExpiryHours > 168)
    errs.requestExpiryHours = 'Enter a whole number from 1 to 168 hours (one week).';
  if (!int(form.bonusFiveStars) || form.bonusFiveStars < 0 || form.bonusFiveStars > 50)
    errs.bonusFiveStars = 'Enter a whole number from 0 to 50.';
  if (!int(form.bonusFourStars) || form.bonusFourStars < 0 || form.bonusFourStars > 50)
    errs.bonusFourStars = 'Enter a whole number from 0 to 50.';
  else if (form.bonusFourStars > form.bonusFiveStars)
    errs.bonusFourStars = 'The 4-star bonus can’t be larger than the 5-star bonus.';
  if (!int(form.maxProofPhotos) || form.maxProofPhotos < 1 || form.maxProofPhotos > 6)
    errs.maxProofPhotos = 'Enter a whole number from 1 to 6 photos.';
  if (!int(form.outboxMaxAttempts) || form.outboxMaxAttempts < 1 || form.outboxMaxAttempts > 10)
    errs.outboxMaxAttempts = 'Enter a whole number from 1 to 10 attempts.';
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.supportEmail.trim()))
    errs.supportEmail = 'Enter a valid support email address.';
  return errs;
}

const NUM_BOUNDS: Record<NumKey, { min: number; max: number; step: number }> = {
  defaultMatchingRadiusKm: { min: 1, max: 50, step: 1 },
  maxMatchingRadiusKm: { min: 1, max: 100, step: 1 },
  sosRadiusKm: { min: 1, max: 25, step: 1 },
  requestExpiryHours: { min: 1, max: 168, step: 1 },
  bonusFiveStars: { min: 0, max: 50, step: 1 },
  bonusFourStars: { min: 0, max: 50, step: 1 },
  maxProofPhotos: { min: 1, max: 6, step: 1 },
  outboxMaxAttempts: { min: 1, max: 10, step: 1 },
  sosAckTimeoutSeconds: { min: 10, max: 600, step: 10 },
  pointsBase: { min: 0, max: 100, step: 1 },
  pointsDifficultyMedium: { min: 0, max: 100, step: 1 },
  pointsDifficultyHigh: { min: 0, max: 200, step: 1 },
  pointsTaskCap: { min: 0, max: 500, step: 1 },
  broadcastLimit: { min: 1, max: 100, step: 1 },
  maxActiveTasksPerVolunteer: { min: 1, max: 20, step: 1 },
  leaderboardMinTasks: { min: 0, max: 100, step: 1 },
};

function NumField({
  id,
  label,
  hint,
  value,
  unit,
  error,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  value: number;
  unit: string;
  error?: string;
  onChange: (value: number) => void;
}) {
  return (
    <Field label={label} htmlFor={id} hint={hint} error={error}>
      <div className={cn('unit-input', error && 'has-error')}>
        <Input
          id={id}
          type="number"
          inputMode="numeric"
          value={Number.isFinite(value) ? value : ''}
          onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))}
        />
        <span className="unit-input__unit">{unit}</span>
      </div>
    </Field>
  );
}

export function AdminSettings() {
  const pushToast = useToastStore((s) => s.push);
  const settings = useAppStore((s) => s.settings);
  const updateSettings = useAppStore((s) => s.adminUpdateSettings);
  const adminActions = useAppStore((s) => s.adminActions);
  const adminLogout = useAppStore((s) => s.adminLogout);

  const [form, setForm] = useState<PlatformSettings>(settings);
  const [touched, setTouched] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    setForm(settings);
  }, [settings]);

  const errors = useMemo(() => validate(form), [form]);
  const hasErrors = Object.keys(errors).length > 0;

  const changedKeys = useMemo(() => {
    const keys: (keyof PlatformSettings)[] = [];
    (Object.keys(FIELD_LABELS) as (keyof PlatformSettings)[]).forEach((k) => {
      const a = k === 'supportEmail' ? String(form[k]).trim() : form[k];
      const b = k === 'supportEmail' ? String(settings[k]).trim() : settings[k];
      if (a !== b) keys.push(k);
    });
    return keys;
  }, [form, settings]);

  const dirty = changedKeys.length > 0;

  const settingsLog = useMemo(
    () => adminActions.filter((a) => a.action === 'settings.updated').slice(0, 6),
    [adminActions],
  );

  const update = <K extends keyof PlatformSettings>(key: K, value: PlatformSettings[K]) => {
    setForm((cur) => ({ ...cur, [key]: value }));
    setTouched(true);
  };

  const setNum = (key: NumKey, value: number) => update(key, value as PlatformSettings[NumKey]);

  const save = () => {
    setTouched(true);
    if (hasErrors) {
      pushToast('Check the highlighted fields before saving.', 'error');
      return;
    }
    const patch: Partial<PlatformSettings> = {};
    changedKeys.forEach((k) => {
      if (k === 'supportEmail') patch.supportEmail = form.supportEmail.trim();
      else (patch as Record<string, number>)[k] = form[k] as number;
    });
    updateSettings(patch);
    setSavedFlash(true);
    window.setTimeout(() => setSavedFlash(false), 2200);
    pushToast(
      `${changedKeys.length} setting${changedKeys.length === 1 ? '' : 's'} saved. Changes apply immediately across the prototype.`,
      'success',
    );
  };

  const discard = () => {
    setForm(settings);
    setTouched(false);
  };

  const restoreDefaults = () => {
    setForm({ ...DEFAULT_SETTINGS });
    setTouched(true);
    pushToast('Defaults loaded into the form — review and save to apply.', 'info');
  };

  const dirtyLabel = (key: keyof PlatformSettings) =>
    changedKeys.includes(key) ? (
      <span className="field-dirty">
        <span className="field-dirty__dot" /> Changed
      </span>
    ) : undefined;

  return (
    <div className="admin-stack">
      <AdminHead
        eyebrow="Programme"
        title="Platform settings"
        lede="The numbers behind matching, SOS alerts, points and proof limits. Changes apply to new actions in this demo immediately and are written to the audit trail with your name."
        actions={
          <>
            <Button variant="secondary" leftIcon={<RotateCcw size={16} />} onClick={restoreDefaults} disabled={hasErrors && !dirty}>
              Load defaults
            </Button>
            <Button leftIcon={<Save size={16} />} disabled={!dirty || hasErrors} onClick={save}>
              Save changes{dirty ? ` (${changedKeys.length})` : ''}
            </Button>
          </>
        }
      />

      {touched && hasErrors && (
        <InlineNotice tone="danger" icon={<AlertTriangle size={17} />} title="Some fields need attention">
          <ul className="notice-list">
            {(Object.keys(errors) as (keyof PlatformSettings)[]).map((k) => (
              <li key={k}>
                <b>{FIELD_LABELS[k]}:</b> {errors[k]}
              </li>
            ))}
          </ul>
        </InlineNotice>
      )}

      {savedFlash && (
        <InlineNotice tone="success" icon={<CheckCircle2 size={17} />}>
          Settings saved. Volunteers, matching and SOS use these values right away in the prototype.
        </InlineNotice>
      )}

      <div className="settings-grid">
        <div className="settings-main">
          {/* Matching */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Matching</p>
                <h2 className="admin-card__title">
                  <MapPin size={18} /> Distance &amp; expiry
                </h2>
                <p className="admin-card__sub">
                  How far requests travel and how long they stay open for volunteers.
                </p>
              </div>
              <span className="admin-card__icon admin-card__icon--emerald">
                <Gauge size={19} />
              </span>
            </div>

            <div className="form-grid">
              <Field
                label={
                  <>
                    Default matching radius {dirtyLabel('defaultMatchingRadiusKm')}
                  </>
                }
                htmlFor="set-default-radius"
                hint="Starting search radius for new requests in matching."
                error={touched ? errors.defaultMatchingRadiusKm : undefined}
              >
                <div className={cn('unit-input', touched && errors.defaultMatchingRadiusKm && 'has-error')}>
                  <Input
                    id="set-default-radius"
                    type="number"
                    inputMode="numeric"
                    value={Number.isFinite(form.defaultMatchingRadiusKm) ? form.defaultMatchingRadiusKm : ''}
                    onChange={(e) => setNum('defaultMatchingRadiusKm', e.target.value === '' ? NaN : Number(e.target.value))}
                  />
                  <span className="unit-input__unit">km</span>
                </div>
              </Field>

              <NumField
                id="set-max-radius"
                label="Maximum matching radius"
                hint="The farthest a citizen or volunteer can widen their search. Must be at least the default."
                value={form.maxMatchingRadiusKm}
                unit="km"
                error={touched ? errors.maxMatchingRadiusKm : undefined}
                onChange={(v) => setNum('maxMatchingRadiusKm', v)}
              />

              <NumField
                id="set-expiry"
                label="Request expiry"
                hint="Open requests older than this are marked expired by the backend scheduler."
                value={form.requestExpiryHours}
                unit="hours"
                error={touched ? errors.requestExpiryHours : undefined}
                onChange={(v) => setNum('requestExpiryHours', v)}
              />

              <NumField
                id="set-sos-radius"
                label="SOS alert radius"
                hint="How far around a live SOS nearby opted-in adult volunteers are alerted. Students are never alerted."
                value={form.sosRadiusKm}
                unit="km"
                error={touched ? errors.sosRadiusKm : undefined}
                onChange={(v) => setNum('sosRadiusKm', v)}
              />
            </div>

            <p className="admin-card__fine">
              <Info size={14} /> SOS uses its own tighter radius and never depends on a volunteer’s personal service
              radius. Changing it never re-alerts volunteers for alerts already in progress.
            </p>
          </section>

          {/* Points */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Rewards</p>
                <h2 className="admin-card__title">
                  <Star size={18} /> Points &amp; bonuses
                </h2>
                <p className="admin-card__sub">
                  Feedback bonuses are added only after the citizen confirms completion and never when a safety concern
                  is flagged.
                </p>
              </div>
              <span className="admin-card__icon admin-card__icon--gold">
                <Sparkles size={19} />
              </span>
            </div>

            <div className="form-grid">
              <NumField
                id="set-five-stars"
                label="5-star feedback bonus"
                hint="Extra points added on top of the category’s base value when a citizen rates 5 stars."
                value={form.bonusFiveStars}
                unit="pts"
                error={touched ? errors.bonusFiveStars : undefined}
                onChange={(v) => setNum('bonusFiveStars', v)}
              />
              <NumField
                id="set-four-stars"
                label="4-star feedback bonus"
                hint="Smaller bonus for a 4-star rating. Can’t exceed the 5-star bonus."
                value={form.bonusFourStars}
                unit="pts"
                error={touched ? errors.bonusFourStars : undefined}
                onChange={(v) => setNum('bonusFourStars', v)}
              />
            </div>

            <InlineNotice tone="neutral" icon={<Info size={17} />}>
              Category base points and urgent-task bonuses come from the seeded category catalogue. Editing those is
              outside this console in the prototype; only feedback bonuses are configurable here. Existing ledger
              entries keep the values they were awarded at.
            </InlineNotice>
          </section>

          {/* Proof & delivery */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Safeguards</p>
                <h2 className="admin-card__title">
                  <Camera size={18} /> Proof &amp; delivery limits
                </h2>
                <p className="admin-card__sub">
                  Photo proof is only ever collected when the citizen explicitly consents, and faces are never required.
                </p>
              </div>
              <span className="admin-card__icon admin-card__icon--violet">
                <SlidersHorizontal size={19} />
              </span>
            </div>

            <div className="form-grid">
              <NumField
                id="set-proof-photos"
                label="Maximum proof photos per task"
                hint="Applies to tasks where the citizen consented to photo proof. Note-only tasks ignore this limit."
                value={form.maxProofPhotos}
                unit="photos"
                error={touched ? errors.maxProofPhotos : undefined}
                onChange={(v) => setNum('maxProofPhotos', v)}
              />
              <NumField
                id="set-outbox-attempts"
                label="Notification retry limit"
                hint="How many times the backend notification outbox retries a failed delivery before parking it."
                value={form.outboxMaxAttempts}
                unit="attempts"
                error={touched ? errors.outboxMaxAttempts : undefined}
                onChange={(v) => setNum('outboxMaxAttempts', v)}
              />
            </div>

            <Field
              label={
                <>
                  Support email {dirtyLabel('supportEmail')}
                </>
              }
              htmlFor="set-support-email"
              hint="Shown on help and safety screens. Use a monitored inbox."
              error={touched ? errors.supportEmail : undefined}
            >
              <div className="input-wrap">
                <Mail size={16} className="input-wrap__icon" />
                <Input
                  id="set-support-email"
                  className="input--with-icon"
                  type="email"
                  autoComplete="email"
                  value={form.supportEmail}
                  onChange={(e) => update('supportEmail', e.target.value)}
                  maxLength={120}
                />
              </div>
            </Field>
          </section>

          <div className={cn('settings-savebar', dirty && 'is-dirty')}>
            <div className="settings-savebar__copy">
              <b>{dirty ? `${changedKeys.length} unsaved change${changedKeys.length === 1 ? '' : 's'}` : 'All changes saved'}</b>
              <small>
                {dirty
                  ? changedKeys.map((k) => FIELD_LABELS[k]).join(' · ')
                  : 'Settings match what the prototype is using right now.'}
              </small>
            </div>
            <div className="settings-savebar__actions">
              <Button variant="ghost" disabled={!dirty} onClick={discard}>
                Discard
              </Button>
              <Button leftIcon={<Save size={16} />} disabled={!dirty || hasErrors} onClick={save}>
                Save changes
              </Button>
            </div>
          </div>
        </div>

        <aside className="settings-side">
          {/* Live summary */}
          <section className="admin-card admin-card--dark">
            <span className="admin-card__dark-pill">
              <Radio size={14} /> Current live values
            </span>
            <h2 className="admin-card__title">What the prototype is using</h2>
            <ul className="dark-stats">
              <li>
                <span>
                  <MapPin size={15} /> Default radius
                </span>
                <b>{settings.defaultMatchingRadiusKm} km</b>
              </li>
              <li>
                <span>
                  <Users size={15} /> Max radius
                </span>
                <b>{settings.maxMatchingRadiusKm} km</b>
              </li>
              <li>
                <span>
                  <Siren size={15} /> SOS radius
                </span>
                <b>{settings.sosRadiusKm} km</b>
              </li>
              <li>
                <span>
                  <Timer size={15} /> Request expiry
                </span>
                <b>{settings.requestExpiryHours} h</b>
              </li>
              <li>
                <span>
                  <Star size={15} /> Bonuses
                </span>
                <b>
                  +{settings.bonusFiveStars} / +{settings.bonusFourStars}
                </b>
              </li>
              <li>
                <span>
                  <Camera size={15} /> Proof photos
                </span>
                <b>max {settings.maxProofPhotos}</b>
              </li>
              <li>
                <span>
                  <BellRing size={15} /> Retry limit
                </span>
                <b>{settings.outboxMaxAttempts}×</b>
              </li>
              <li>
                <span>
                  <Mail size={15} /> Support
                </span>
                <b className="is-small">{settings.supportEmail}</b>
              </li>
            </ul>
          </section>

          {/* Fixed safety rules */}
          <section className="admin-card">
            <h2 className="admin-card__title">
              <ShieldCheck size={18} /> Non-negotiable safety rules
            </h2>
            <p className="admin-card__sub">
              These are fixed in product code rather than settings, so no configuration can switch them off.
            </p>
            <ul className="check-list">
              <li>
                <Siren size={16} /> Medical emergencies route straight to SOS with a one-tap <b>Call 112</b> — they
                never enter matching.
              </li>
              <li>
                <ShieldCheck size={16} /> HelpX never claims police, ambulance or fire services were notified. Only
                the citizen’s own 112 call or an admin’s manual log counts.
              </li>
              <li>
                <Users size={16} /> AI ranks volunteers; the citizen always confirms who they want.
              </li>
              <li>
                <FileCheck2 size={16} /> Before confirmation, only first name, last initial and approximate area are
                shown. Exact address and phone unlock after confirmation.
              </li>
              <li>
                <Camera size={16} /> Photo proof requires explicit citizen consent and never forces faces.
              </li>
              <li>
                <Percent size={16} /> Student volunteers never receive SOS alerts or leaderboard placement, and ages are
                never displayed to citizens.
              </li>
            </ul>
          </section>

          {/* Change history */}
          <section className="admin-card">
            <div className="admin-card__head">
              <div>
                <p className="eyebrow">Audit trail</p>
                <h2 className="admin-card__title">Recent settings changes</h2>
              </div>
              <Clock size={17} className="admin-card__head-icon" />
            </div>
            {settingsLog.length === 0 ? (
              <p className="admin-card__fine admin-card__fine--top">
                <Info size={14} /> No changes since the demo was seeded. Saved edits appear here with the admin name
                and fields touched.
              </p>
            ) : (
              <ul className="settings-log">
                {settingsLog.map((a) => (
                  <li key={a.id}>
                    <span className="settings-log__dot" />
                    <div>
                      <b>{a.detail}</b>
                      <small>
                        {a.actor} · {formatDate(a.at)} · {timeAgo(a.at)}
                      </small>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Prototype tools */}
          <section className="admin-card">
            <h2 className="admin-card__title">
              <RotateCcw size={18} /> Prototype tools
            </h2>
            <p className="admin-card__sub">
              Reset everything in this browser — requests, offers, SOS alerts, verifications, reports, certificates,
              ledger entries and settings — back to the seeded demo state.
            </p>
            <div className="side-card__actions">
              <Button variant="danger-soft" block leftIcon={<RotateCcw size={16} />} onClick={() => setResetOpen(true)}>
                Reset all demo data
              </Button>
              <Link to="/admin/reports" className="btn btn--ghost btn--md btn--block">
                <span className="btn__label">Review open reports</span>
              </Link>
            </div>
          </section>
        </aside>
      </div>

      {/* Reset modal */}
      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        size="sm"
        eyebrow="Prototype tool"
        title="Reset the whole demo workspace?"
        footer={
          <>
            <Button variant="ghost" onClick={() => setResetOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              leftIcon={<RotateCcw size={16} />}
              onClick={() => {
                setResetOpen(false);
                void adminLogout();
                pushToast('Admin session cleared. Settings restored to defaults.', 'info');
                window.location.assign('/admin/login');
              }}
            >
              Reset everything
            </Button>
          </>
        }
      >
        <div className="resolve-form">
          <p className="modal-fine">
            Every request, offer, SOS alert, verification, report, certificate, ledger entry and setting changed in this
            browser will be cleared, and all seeded personas restored. You’ll be signed out of the admin console.
          </p>
          <InlineNotice tone="warning" icon={<AlertTriangle size={17} />}>
            This can’t be undone. Open tasks and live SOS records in this demo will be lost.
          </InlineNotice>
        </div>
      </Modal>
    </div>
  );
}
