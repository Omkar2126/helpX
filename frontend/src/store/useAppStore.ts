import { create } from 'zustand';
import {
  ApiError,
  api,
  errorMessage,
  getAccessToken,
  getStoredSession,
  isApiError,
  loginRequest,
  logoutRequest,
  onSessionChange,
  saveTokens,
  setStoredSession,
  startHeartbeat,
  uploadToTicket,
  type StoredSession,
} from '../lib/api';
import type {
  AccountAdminRead,
  AdminActionRead,
  AccountDeletionStatus,
  AdminVerificationRead,
  AuthSessionResponse,
  CertificateRead,
  DashboardMetricsRead,
  DisputeRead,
  DocumentRead,
  DocumentUploadTicket,
  FeedbackRead,
  InstitutionRead,
  LeaderboardRead,
  MeResponse,
  NearbyRequestDetailRead,
  NearbyRequestRead,
  NotificationListResponse,
  OfferForCitizenRead,
  OfferRead,
  Page,
  PointsSummaryRead,
  PointsSummaryRead as PointsSummary,
  ProofUploadTicket,
  QualificationRead,
  RequestEventRead,
  RequestRead,
  RewardItemRead,
  SafetyReportRead,
  SettingRead,
  SosAcknowledgeResponse,
  SosRead,
  SosVolunteerAlertRead,
  TaskRead,
  TokenPair,
  TrustedContactRead,
  VerificationRead,
} from '../lib/backend-types';
import {
  adminProfileFromMe,
  colorFor,
  fetchAllPages,
  firstNameOf,
  initialsOf,
  mapAdminAction,
  mapAdminUser,
  mapAdminVerification,
  mapAi,
  mapBadge,
  mapCandidate,
  mapCertificate,
  mapCitizenProfile,
  mapDispute,
  mapEvent,
  mapLedger,
  mapMetrics,
  mapNotification,
  mapOffer,
  mapOfferStatus,
  mapProof,
  mapQualification,
  mapRequest,
  mapReward,
  mapSafetyReport,
  mapSettingItems,
  mapSettings,
  mapSos,
  mapSosAlertForVolunteer,
  mapTask,
  mapTrustedContact,
  mapVerification,
  mapVolunteerProfile,
  mapNearbyRequest,
  notificationLink,
  PAGE_SIZE,
} from '../lib/mappers';
import { AREAS, getCategory } from '../data/catalog';
import { draftTitle } from '../lib/ai';
import type {
  AdminAction,
  AdminMetrics,
  AdminProfile,
  AdminUser,
  AppNotification,
  BadgeDef,
  CertificateDef,
  CitizenProfile,
  Dispute,
  HelpRequest,
  Institution,
  IssuedCertificate,
  LeaderboardEntry,
  LedgerEntry,
  MatchingCandidate,
  Offer,
  PlatformSettings,
  RequestDraft,
  RequestEvent,
  Role,
  SafetyReport,
  SettingItem,
  SosAlert,
  SosCategory,
  TrustedContact,
  Urgency,
  VerificationApplication,
  VerificationInfo,
  VolunteerProfile,
} from '../types';

// ─────────────────────────────────────────────────────────────────────────
// Types
// ─────────────────────────────────────────────────────────────────────────

export type Result<T = undefined> = { ok: true; data?: T } | { ok: false; error: string; code?: string };

export interface NewSosInput {
  category: SosCategory;
  description?: string;
}

export interface ReportInput {
  /** UI role is accepted for compatibility; the backend derives the reporter from the token. */
  reporterRole?: 'citizen' | 'volunteer';
  reportedName?: string;
  reportedAccountId?: string;
  category: string;
  description: string;
  requestId?: string;
  assignmentId?: string;
  severity?: 'low' | 'medium' | 'high' | 'critical';
  requestTitle?: string;
}

export interface TaskProofInput {
  file: File;
  caption?: string;
}

export interface RegisterCitizenInput {
  fullName: string;
  email: string;
  password: string;
  phone?: string;
  preferredLanguage?: string;
  dateOfBirth?: string;
  locality?: string;
  city?: string;
  state?: string;
}

export interface RegisterVolunteerInput {
  fullName: string;
  email: string;
  password: string;
  phone?: string;
  preferredLanguage?: string;
  volunteerType: 'adult' | 'student';
  dateOfBirth: string;
  institutionId?: string | null;
  guardianConsent?: boolean;
  guardianContact?: string;
  city?: string;
  languages?: string[];
}

export interface MyVerificationInput {
  documentType: string;
  files: File[];
  guardianConsent?: boolean;
  guardianContact?: string;
}

const SAFETY_CATEGORY_VALUES = ['harassment', 'safety_concern', 'fraud', 'inappropriate_behaviour', 'privacy', 'other'];

// ─────────────────────────────────────────────────────────────────────────
// Defaults
// ─────────────────────────────────────────────────────────────────────────

const DRAFT_KEY = 'helpx.draft.v2';
const DISMISSED_KEY = 'helpx.dismissedAlerts.v2';

/** Backend defaults (from GET /admin/settings). Refreshed for real when an admin signs in. */
const DEFAULT_SETTINGS: PlatformSettings = {
  defaultMatchingRadiusKm: 10,
  maxMatchingRadiusKm: 50,
  sosRadiusKm: 5,
  requestExpiryHours: 72,
  bonusFiveStars: 5,
  bonusFourStars: 2,
  maxProofPhotos: 3,
  outboxMaxAttempts: 5,
  supportEmail: 'support@helpx.org',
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

const EMPTY_CITIZEN_PROFILE: CitizenProfile = {
  id: '',
  name: '',
  initials: '',
  phone: '',
  email: '',
  area: '',
  city: '',
  language: 'en',
  joinedAt: new Date(0).toISOString(),
  largerText: false,
};

const EMPTY_VOLUNTEER_PROFILE: VolunteerProfile = {
  id: '',
  name: '',
  initials: '',
  phone: '',
  email: '',
  area: '',
  city: '',
  accountType: 'adult',
  volunteerCode: '',
  rating: 0,
  ratingCount: 0,
  tasksCompleted: 0,
  points: 0,
  lifetimeEarned: 0,
  serviceRadiusKm: 5,
  skills: [],
  available: false,
  sosOptIn: false,
  sosEligible: false,
  leaderboardOptIn: false,
  bio: '',
  languages: [],
  joinedAt: new Date(0).toISOString(),
  qualifications: [],
  verified: false,
};

const EMPTY_ADMIN_PROFILE: AdminProfile = { name: '', initials: '', role: 'Administrator' };

const EMPTY_CITIZEN = { signedIn: false, profile: EMPTY_CITIZEN_PROFILE, verification: { status: 'not_started' } as VerificationInfo };
const EMPTY_VOLUNTEER = {
  signedIn: false,
  profile: EMPTY_VOLUNTEER_PROFILE,
  verification: { status: 'not_started' } as VerificationInfo,
  ledger: [] as LedgerEntry[],
  badges: [] as BadgeDef[],
  certificates: [] as IssuedCertificate[],
};
const EMPTY_ADMIN = { signedIn: false, profile: EMPTY_ADMIN_PROFILE };

function readDraft(): RequestDraft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const d = JSON.parse(raw) as Partial<RequestDraft>;
    if (d && typeof d.category === 'string' && typeof d.description === 'string') return d as RequestDraft;
  } catch {
    /* ignore corrupt draft */
  }
  return null;
}

function readDismissed(): string[] {
  try {
    const raw = localStorage.getItem(DISMISSED_KEY);
    if (!raw) return [];
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? arr.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

function persistDraft(draft: RequestDraft | null) {
  try {
    if (draft) localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    else localStorage.removeItem(DRAFT_KEY);
  } catch {
    /* storage unavailable */
  }
}

function persistDismissed(keys: string[]) {
  try {
    localStorage.setItem(DISMISSED_KEY, JSON.stringify(keys.slice(-100)));
  } catch {
    /* storage unavailable */
  }
}

const AUTH_CODES = new Set([
  'TOKEN_EXPIRED',
  'TOKEN_REVOKED',
  'INVALID_TOKEN',
  'UNAUTHORIZED',
  'AUTH_REQUIRED',
  'ACCOUNT_SUSPENDED',
  'ACCOUNT_PENDING_DELETION',
  'ACCOUNT_NOT_ACTIVE',
]);

function isAuthFailure(err: unknown): boolean {
  if (!isApiError(err)) return false;
  return err.status === 401 || AUTH_CODES.has(err.code);
}

/** Runs an optional request, swallowing non-auth failures so one unavailable section never blanks the app. */
async function safe<T>(p: Promise<T>, fallback: T): Promise<T> {
  try {
    return await p;
  } catch (err) {
    if (isAuthFailure(err)) throw err;
    return fallback;
  }
}

function errorResult<T = undefined>(err: unknown, fallback?: string): Result<T> {
  return {
    ok: false,
    error: errorMessage(err, fallback),
    code: isApiError(err) ? err.code : undefined,
  };
}

function languageCode(value: string): string {
  const map: Record<string, string> = {
    English: 'en',
    Hindi: 'hi',
    'हिन्दी (Hindi)': 'hi',
    Punjabi: 'pa',
    'ਪੰਜਾਬੀ (Punjabi)': 'pa',
    Urdu: 'ur',
    'اردو (Urdu)': 'ur',
    Bengali: 'bn',
    'বাংলা (Bengali)': 'bn',
    Tamil: 'ta',
    'தமிழ் (Tamil)': 'ta',
    Marathi: 'mr',
    'मराठी (Marathi)': 'mr',
  };
  return map[value] ?? value;
}

// ─────────────────────────────────────────────────────────────────────────
// Store interface
// ─────────────────────────────────────────────────────────────────────────

interface AppState {
  // session / sync metadata
  authRole: Role | null;
  bootstrapped: boolean;
  loading: boolean;
  syncing: boolean;
  realtimeConnected: boolean;
  lastSyncedAt: string | null;
  syncError: string | null;

  // role slices (same shape as the prototype store)
  citizen: typeof EMPTY_CITIZEN;
  volunteer: typeof EMPTY_VOLUNTEER;
  admin: typeof EMPTY_ADMIN;

  // shared data
  requests: HelpRequest[];
  offers: Offer[];
  sosAlerts: SosAlert[];
  notifications: AppNotification[];
  trustedContacts: TrustedContact[];
  verificationQueue: VerificationApplication[];
  safetyReports: SafetyReport[];
  disputes: Dispute[];
  adminUsers: AdminUser[];
  adminActions: AdminAction[];
  adminCertificates: IssuedCertificate[];
  settings: PlatformSettings;
  settingItems: SettingItem[];
  adminMetrics: AdminMetrics | null;
  adminQualifications: QualificationView[];
  institutions: Institution[];
  rewards: CertificateDef[];
  leaderboard: LeaderboardEntry[];
  leaderboardNote: string;
  awards: Record<string, number>;
  draft: RequestDraft | null;
  dismissedAlerts: string[];
  pendingSosCategory: SosCategory | null;
  pendingSosDescription: string | null;
}

type QualificationView = ReturnType<typeof mapQualification>;

interface AppActions {
  // lifecycle
  bootstrap: () => Promise<void>;
  refreshAll: () => Promise<void>;
  startSync: () => void;
  stopSync: () => void;
  loadVolunteerRequestDetail: (requestId: string) => Promise<void>;
  loadAdminRequestDetail: (requestId: string) => Promise<void>;
  loadInstitutions: () => Promise<void>;

  // auth
  signIn: (email: string, password: string) => Promise<Result<Role>>;
  registerCitizen: (input: RegisterCitizenInput) => Promise<Result<Role>>;
  registerVolunteer: (input: RegisterVolunteerInput) => Promise<Result<Role>>;
  signOutCitizen: () => Promise<void>;
  signOutVolunteer: () => Promise<void>;
  adminLogout: () => Promise<void>;
  requestAccountDeletion: (role: 'citizen' | 'volunteer') => Promise<Result<void>>;

  // citizen / volunteer profile
  updateCitizenProfile: (partial: Partial<CitizenProfile>) => Promise<Result<void>>;
  updateVolunteerProfile: (partial: Partial<VolunteerProfile>) => Promise<Result<void>>;
  toggleAvailability: () => Promise<Result<void>>;
  addQualification: (title: string, issuer: string, qualificationType?: string) => Promise<Result<void>>;

  // verification
  submitMyVerification: (input: MyVerificationInput) => Promise<Result<void>>;

  // trusted contacts
  addTrustedContact: (contact: Omit<TrustedContact, 'id'>) => Promise<Result<void>>;
  updateTrustedContact: (id: string, partial: Partial<Omit<TrustedContact, 'id'>>) => Promise<Result<void>>;
  removeTrustedContact: (id: string) => Promise<Result<void>>;

  // citizen requests
  saveDraft: (draft: RequestDraft) => void;
  patchDraft: (partial: Partial<RequestDraft>) => void;
  clearDraft: () => void;
  createRequestFromDraft: () => Promise<Result<string>>;
  selectOffer: (requestId: string, offerId: string) => Promise<Result<void>>;
  confirmCompletionByCitizen: (requestId: string) => Promise<Result<void>>;
  submitCitizenFeedback: (
    requestId: string,
    rating: number,
    comment: string,
    safetyFlag: boolean,
    safetyDetail?: string,
  ) => Promise<Result<void>>;
  cancelCitizenRequest: (requestId: string, reason: string) => Promise<Result<void>>;
  reportConcern: (input: ReportInput) => Promise<Result<string>>;
  createDispute: (requestId: string, reason: string) => Promise<Result<void>>;

  // SOS
  createSos: (input: NewSosInput) => Promise<Result<string>>;
  acknowledgeSos: (recipientIdOrSosId: string, _volunteerId?: string) => Promise<Result<void>>;
  cancelSos: (sosId: string) => Promise<Result<void>>;
  adminResolveSos: (sosId: string, note: string) => Promise<Result<void>>;
  adminMarkAuthorities: (sosId: string, note: string) => Promise<Result<void>>;
  adminEscalateSos: (sosId: string, note: string, authoritiesNotified: boolean) => Promise<Result<void>>;

  // volunteer tasks & offers
  expressInterest: (requestId: string, note: string) => Promise<Result<string>>;
  withdrawOffer: (offerId: string) => Promise<Result<void>>;
  startTask: (requestId: string) => Promise<Result<void>>;
  addTaskProof: (requestId: string, proof: TaskProofInput) => Promise<Result<void>>;
  finishTask: (requestId: string, note: string) => Promise<Result<void>>;
  cancelVolunteerTask: (requestId: string, reason: string) => Promise<Result<void>>;

  // rewards / notifications
  redeemCertificate: (defIdOrCode: string) => Promise<Result<IssuedCertificate>>;
  markNotificationRead: (id: string) => Promise<void>;
  markAllRead: (audience: AppNotification['audience']) => Promise<void>;

  // admin
  adminDecideVerification: (
    id: string,
    decision: 'approved' | 'rejected' | 'resubmission_requested',
    note: string,
  ) => Promise<Result<void>>;
  adminRevokeVerification: (id: string, reason: string) => Promise<Result<void>>;
  adminResolveReport: (
    id: string,
    status: 'resolved' | 'dismissed',
    note: string,
    suspendReported?: boolean,
  ) => Promise<Result<void>>;
  adminResolveDispute: (id: string, outcome: 'complete_task' | 'cancel_task' | 'reopen', note: string) => Promise<Result<void>>;
  adminSuspendUser: (id: string, reason: string, hours?: number) => Promise<Result<void>>;
  adminRestoreUser: (id: string, reason: string) => Promise<Result<void>>;
  adminUpdateSettings: (partial: Partial<PlatformSettings>) => Promise<Result<void>>;
  adminAdjustPoints: (userId: string, delta: number, reason: string) => Promise<Result<void>>;
  adminDecideQualification: (id: string, decision: 'approve' | 'reject', note: string) => Promise<Result<void>>;
  adminPreviewMatching: (requestId: string, radiusKm?: number) => Promise<Result<MatchingCandidate[]>>;

  // misc local UI state
  setPendingSos: (category: SosCategory | null, description?: string | null) => void;
  dismissAlert: (key: string) => void;
}

export type AppStore = AppState & AppActions;

// ─────────────────────────────────────────────────────────────────────────
// Module-level sync handles (one tab = one session)
// ─────────────────────────────────────────────────────────────────────────

let pollTimer: ReturnType<typeof setInterval> | null = null;
let stopHeartbeatFn: (() => void) | null = null;
let removeFocusListener: (() => void) | null = null;
let removeVisibilityListener: (() => void) | null = null;
let pollInFlight = false;
let bootstrapPromise: Promise<void> | null = null;

function clearSyncHandles() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  stopHeartbeatFn?.();
  stopHeartbeatFn = null;
  removeFocusListener?.();
  removeFocusListener = null;
  removeVisibilityListener?.();
  removeVisibilityListener = null;
}

// ─────────────────────────────────────────────────────────────────────────
// Store
// ─────────────────────────────────────────────────────────────────────────

export const useAppStore = create<AppStore>()((set, get) => {
  /** Resets every role slice and shared collection to the signed-out state. */
  const resetLocal = (opts: { keepDraft?: boolean } = {}) => {
    clearSyncHandles();
    if (!opts.keepDraft) persistDraft(null);
    persistDismissed([]);
    set({
      authRole: null,
      loading: false,
      syncing: false,
      realtimeConnected: false,
      lastSyncedAt: null,
      syncError: null,
      citizen: { ...EMPTY_CITIZEN, verification: { status: 'not_started' } },
      volunteer: {
        ...EMPTY_VOLUNTEER,
        profile: { ...EMPTY_VOLUNTEER_PROFILE },
        verification: { status: 'not_started' },
        ledger: [],
        badges: [],
        certificates: [],
      },
      admin: { ...EMPTY_ADMIN, profile: { ...EMPTY_ADMIN_PROFILE } },
      requests: [],
      offers: [],
      sosAlerts: [],
      notifications: [],
      trustedContacts: [],
      verificationQueue: [],
      safetyReports: [],
      disputes: [],
      adminUsers: [],
      adminActions: [],
      adminCertificates: [],
      settings: DEFAULT_SETTINGS,
      settingItems: [],
      adminMetrics: null,
      adminQualifications: [],
      rewards: [],
      leaderboard: [],
      leaderboardNote: '',
      awards: {},
      draft: opts.keepDraft ? get().draft : null,
      dismissedAlerts: [],
      pendingSosCategory: null,
      pendingSosDescription: null,
    });
  };

  const handleAuthFailure = () => {
    setStoredSession(null);
    resetLocal({ keepDraft: false });
  };

  // When the API client drops the session (failed refresh in any request), clear local state too.
  onSessionChange((session) => {
    if (!session && get().authRole) resetLocal({ keepDraft: true });
  });

  // ── Role data loaders ─────────────────────────────────────────────────

  const loadInstitutionsInto = async (): Promise<Institution[]> => {
    try {
      const list = await api.get<InstitutionRead[]>('/institutions');
      return list.map((i) => ({
        id: i.id,
        name: i.name,
        institutionType: i.institution_type,
        city: i.city ?? null,
        state: i.state ?? null,
      }));
    } catch {
      return get().institutions;
    }
  };

  const institutionName = (id: string | null | undefined, list: Institution[]): string | undefined =>
    id ? list.find((i) => i.id === id)?.name : undefined;

  // ── Citizen loader ────────────────────────────────────────────────────
  const loadCitizenData = async (me: MeResponse): Promise<void> => {
    const account = me.account;
    const profile = mapCitizenProfile(me);
    profile.largerText = get().citizen.profile.largerText;
    const institutions = await loadInstitutionsInto();

    const [verifRes, reqItems, sosItems, notifRes, contactItems, reportItems, disputeItems] = await Promise.all([
      safe(api.get<VerificationRead | null>('/verifications/me'), null),
      safe(fetchAllPages<RequestRead>((page, page_size) => api.get('/requests', { page, page_size })), [] as RequestRead[]),
      safe(api.get<SosRead[]>('/sos/me'), [] as SosRead[]),
      safe(api.get<NotificationListResponse>('/notifications', { page_size: 50 }), { items: [], total: 0, page: 1, page_size: 50, unread: 0 }),
      safe(api.get<TrustedContactRead[]>('/trusted-contacts'), [] as TrustedContactRead[]),
      safe(api.get<SafetyReportRead[]>('/safety/reports/me'), [] as SafetyReportRead[]),
      safe(api.get<DisputeRead[]>('/disputes/me'), [] as DisputeRead[]),
    ]);

    const verification = mapVerification(verifRes, {
      institution: institutionName(verifRes?.institution_id, institutions),
    });

    // Per-request detail, offers, events and feedback (bounded fan-out).
    const sorted = [...reqItems].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
    const perRequest = await Promise.all(
      sorted.map(async (item) => {
        const [detail, offersRes, eventsRes, feedbackRes] = await Promise.all([
          safe(api.get<RequestRead>(`/requests/${item.id}`), item),
          safe(api.get<OfferForCitizenRead[]>(`/requests/${item.id}/offers`), [] as OfferForCitizenRead[]),
          safe(api.get<RequestEventRead[]>(`/requests/${item.id}/events`), [] as RequestEventRead[]),
          safe(api.get<FeedbackRead | null>(`/requests/${item.id}/feedback`), null),
        ]);
        const req = mapRequest(detail, 'citizen', {
          citizenName: account.full_name,
          citizenPhone: account.phone ?? '',
          citizenShort: firstNameOf(account.full_name),
        });
        req.timeline = eventsRes.map(mapEvent);
        req.proofs = eventsRes
          .filter((e) => e.event_type === 'assignment.proof_uploaded')
          .map((e, idx) => ({
            id: `${e.id}-${idx}`,
            fileName: 'Photo proof',
            contentType: 'image/*',
            url: null,
            addedAt: e.created_at,
          }));
        if (feedbackRes) {
          req.rating = feedbackRes.rating;
          req.feedback = feedbackRes.comment ?? undefined;
          req.safetyFlag = feedbackRes.safety_issue_flag;
          req.feedbackSubmitted = true;
        }
        return { req, offers: offersRes.map(mapOffer) };
      }),
    );
    const requests = perRequest.map((p) => p.req);
    const offers = perRequest.flatMap((p) => p.offers);

    const sosAlerts: SosAlert[] = sosItems.map((s) => ({
      ...mapSos(s, { areaFallback: profile.area }),
      isSelfCitizen: true,
      citizenName: account.full_name,
      citizenPhone: account.phone ?? null,
    }));

    const requestTitle = new Map(requests.map((r) => [r.id, r.title]));
    const safetyReports = reportItems.map((r) =>
      mapSafetyReport(r, {
        reporterName: account.full_name,
        reporterRole: 'citizen',
        requestTitle: r.request_id ? requestTitle.get(r.request_id) : undefined,
        self: true,
      }),
    );
    const disputes = disputeItems.map((d) =>
      mapDispute(d, {
        requestTitle: requestTitle.get(d.request_id),
        raisedBy: account.full_name,
        raisedByRole: 'citizen',
      }),
    );

    set({
      authRole: 'citizen',
      citizen: { signedIn: true, profile, verification },
      requests,
      offers,
      sosAlerts,
      notifications: notifRes.items.map((n) => mapNotification(n, 'citizen')),
      trustedContacts: contactItems.map(mapTrustedContact),
      safetyReports,
      disputes,
      institutions,
    });
  };

  // ── Volunteer loader ──────────────────────────────────────────────────
  const loadVolunteerData = async (me: MeResponse): Promise<void> => {
    const account = me.account;
    const myId = account.id;
    const institutions = await loadInstitutionsInto();

    const [profileRes, points, quals, verifRes, nearby, tasks, alertItems, notifRes, rewardItems, certRes, board] = await Promise.all([
      safe(api.get<unknown>('/volunteer/profile'), null),
      safe(api.get<PointsSummaryRead>('/volunteer/points'), null),
      safe(api.get<QualificationRead[]>('/volunteer/qualifications'), [] as QualificationRead[]),
      safe(api.get<VerificationRead | null>('/verifications/me'), null),
      safe(
        api.get<Page<NearbyRequestRead>>('/volunteer/requests/nearby', { page_size: PAGE_SIZE }),
        { items: [], total: 0, page: 1, page_size: PAGE_SIZE } as Page<NearbyRequestRead>,
      ),
      safe(
        api.get<Page<TaskRead>>('/volunteer/tasks', { page_size: PAGE_SIZE }),
        { items: [], total: 0, page: 1, page_size: PAGE_SIZE } as Page<TaskRead>,
      ),
      safe(api.get<SosVolunteerAlertRead[]>('/volunteer/sos/alerts', { limit: 50 }), [] as SosVolunteerAlertRead[]),
      safe(api.get<NotificationListResponse>('/notifications', { page_size: 50 }), { items: [], total: 0, page: 1, page_size: 50, unread: 0 }),
      safe(api.get<RewardItemRead[]>('/volunteer/rewards'), [] as RewardItemRead[]),
      safe(api.get<Page<Parameters<typeof mapCertificate>[0]>>('/volunteer/certificates', { page_size: PAGE_SIZE }), {
        items: [],
        total: 0,
        page: 1,
        page_size: PAGE_SIZE,
      }),
      safe(api.get<LeaderboardRead>('/volunteer/leaderboard', { limit: 20 }), { entries: [], note: '' }),
    ]);
    void profileRes;

    const volunteerProfile = mapVolunteerProfile(me, { points, qualifications: quals });
    const prev = get().volunteer;
    const verification = mapVerification(verifRes, {
      code: volunteerProfile.volunteerCode || undefined,
      institution: institutionName(verifRes?.institution_id, institutions),
    });

    const taskRequests: HelpRequest[] = tasks.items.map((t) => mapTask(t, myId));
    const taskRequestIds = new Set(taskRequests.map((r) => r.id));
    const feedRequests: HelpRequest[] = nearby.items
      .filter((n) => !(taskRequestIds.has(n.id) && n.my_offer_status === 'selected'))
      .map((n) => {
        const mapped = mapNearbyRequestWithSelf(n, myId);
        return mapped;
      })
      .filter((r) => !(r.status === 'assigned' && taskRequestIds.has(r.id)));

    // Offers list keeps the viewer's own offers (id `self-<requestId>` until the real id is known).
    const selfOffers: Offer[] = nearby.items
      .filter((n) => n.my_offer_status && n.my_offer_status !== 'rejected' && n.my_offer_status !== 'expired')
      .map((n) => ({
        id: `self-${n.id}`,
        requestId: n.id,
        volunteerId: myId,
        volunteerName: account.full_name,
        initials: initialsOf(account.full_name),
        color: colorFor(myId),
        rating: volunteerProfile.rating,
        ratingCount: volunteerProfile.ratingCount,
        tasksCompleted: volunteerProfile.tasksCompleted,
        skills: volunteerProfile.skills,
        verifiedQualifications: volunteerProfile.qualifications.filter((q) => q.status === 'approved').map((q) => q.title),
        status: mapOfferStatus(n.my_offer_status!),
        createdAt: n.posted_at ?? new Date().toISOString(),
        volunteerCode: volunteerProfile.volunteerCode,
        accountType: volunteerProfile.accountType,
        isSelf: true,
      }));

    const sosAlerts: SosAlert[] =
      volunteerProfile.accountType === 'student'
        ? []
        : alertItems.map((a) => mapSosAlertForVolunteer(a, myId));

    const awards: Record<string, number> = {};
    for (const r of rewardItems) awards[r.code] = r.points_cost;

    set((state) => ({
      authRole: 'volunteer',
      volunteer: {
        signedIn: true,
        profile: volunteerProfile,
        verification,
        ledger: (points?.recent_transactions ?? []).map(mapLedger),
        badges: (points?.badges ?? []).map(mapBadge),
        certificates: certRes.items.map(mapCertificate),
      },
      requests: [...taskRequests, ...feedRequests],
      offers: selfOffers,
      sosAlerts,
      notifications: notifRes.items.map((n) => mapNotification(n, 'volunteer')),
      rewards: rewardItems.map(mapReward),
      leaderboard: board.entries.map((e) => ({
        rank: e.rank,
        displayName: e.display_name,
        points: e.points,
        completedTasks: e.completed_tasks,
        volunteerCode: e.volunteer_code ?? null,
      })),
      leaderboardNote: board.note,
      awards,
      institutions,
      // Keep the rows returned by nearby detail (eligibility, real offer ids) if they were just fetched.
      ...(Object.keys(state.awards).length ? {} : {}),
    }));
  };

  /** Nearby item → HelpRequest, keeping the viewer's own offer id when present. */
  const mapNearbyRequestWithSelf = (n: NearbyRequestRead, myId: string): HelpRequest => {
    const mapped = mapNearbyRequest(n);
    if (n.my_offer_status === 'selected') {
      mapped.volunteerId = myId;
    }
    return mapped;
  };

  // ── Admin loader ──────────────────────────────────────────────────────
  const loadAdminData = async (me: MeResponse): Promise<void> => {
    const adminId = me.account.id;
    const [dash, verifItems, reqItems, sosItems, repItems, dispItems, settingsRaw, quals, notifRes, accounts, institutions, actionItems] =
      await Promise.all([
        api.get<DashboardMetricsRead>('/admin/dashboard'),
        safe(
          fetchAllPages<AdminVerificationRead>((page, page_size) => api.get('/admin/verifications', { page, page_size })),
          [] as AdminVerificationRead[],
        ),
        safe(fetchAllPages<RequestRead>((page, page_size) => api.get('/admin/requests', { page, page_size })), [] as RequestRead[]),
        safe(
          fetchAllPages<SosRead>((page, page_size) => api.get('/admin/sos', { page, page_size })),
          [] as SosRead[],
        ),
        safe(
          fetchAllPages<SafetyReportRead>((page, page_size) => api.get('/admin/safety-reports', { page, page_size })),
          [] as SafetyReportRead[],
        ),
        safe(
          fetchAllPages<DisputeRead>((page, page_size) => api.get('/admin/disputes', { page, page_size })),
          [] as DisputeRead[],
        ),
        safe(api.get<SettingRead[]>('/admin/settings'), [] as SettingRead[]),
        safe(api.get<QualificationRead[]>('/admin/qualifications'), [] as QualificationRead[]),
        safe(api.get<NotificationListResponse>('/notifications', { page_size: 50 }), { items: [], total: 0, page: 1, page_size: 50, unread: 0 }),
        safe(
          fetchAllPages<AccountAdminRead>((page, page_size) => api.get('/admin/accounts', { page, page_size })),
          [] as AccountAdminRead[],
        ),
        loadInstitutionsInto(),
        safe(
          fetchAllPages<AdminActionRead>((page, page_size) => api.get('/admin/actions', { page, page_size })),
          [] as AdminActionRead[],
        ),
      ]);

    const accountMap = new Map(accounts.map((a) => [a.id, a]));

    // Details for non-terminal requests carry the active volunteer and assignment id.
    const needsDetail = reqItems.filter((r) =>
      ['open', 'offers_received', 'volunteer_confirmed', 'in_progress', 'awaiting_completion_confirmation', 'disputed'].includes(r.status),
    );
    const detailPairs = await Promise.all(
      needsDetail.map(async (r) => [r.id, await safe(api.get<RequestRead>(`/admin/requests/${r.id}`), r)] as const),
    );
    const detailMap = new Map(detailPairs);

    const requests: HelpRequest[] = reqItems.map((item) => {
      const detail = detailMap.get(item.id) ?? item;
      const citizen = accountMap.get(detail.citizen_id);
      const mapped = mapRequest(detail, 'admin', {
        citizenName: citizen?.full_name ?? 'Citizen',
        citizenPhone: citizen?.phone ?? undefined,
        citizenShort: firstNameOf(citizen?.full_name ?? 'Citizen'),
        volunteer: detail.active_volunteer ?? null,
        assignmentId: detail.active_assignment_id ?? null,
      });
      return mapped;
    });

    const requestTitle = new Map(requests.map((r) => [r.id, r.title]));
    const requestCitizen = new Map(requests.map((r) => [r.id, r.citizenId]));

    const sosAlerts: SosAlert[] = sosItems.map((s) => {
      const citizen = accountMap.get(s.citizen_id);
      return {
        ...mapSos(s, { areaFallback: citizen ? '' : '' }),
        citizenName: citizen?.full_name ?? 'Citizen',
        citizenPhone: citizen?.phone ?? null,
      };
    });

    const safetyReports: SafetyReport[] = repItems.map((r) => {
      const reporter = accountMap.get(r.reporter_id);
      const reported = r.reported_account_id ? accountMap.get(r.reported_account_id) : undefined;
      return mapSafetyReport(r, {
        reporterName: reporter?.full_name ?? 'Unknown reporter',
        reporterRole: reporter?.role === 'volunteer' ? 'volunteer' : 'citizen',
        reportedName: reported?.full_name ?? (r.reported_account_id ? 'Account' : 'Not specified'),
        requestTitle: r.request_id ? requestTitle.get(r.request_id) : undefined,
      });
    });

    const disputes: Dispute[] = dispItems.map((d) => {
      const raiser = accountMap.get(d.raised_by_id);
      const requestId = d.request_id;
      const raiserIsVolunteer = raiser?.role === 'volunteer';
      const citizenId = requestId ? requestCitizen.get(requestId) : undefined;
      const against = raiserIsVolunteer
        ? accountMap.get(citizenId ?? '')?.full_name ?? 'Citizen'
        : 'Volunteer';
      return mapDispute(d, {
        requestTitle: requestTitle.get(d.request_id),
        raisedBy: raiser?.full_name ?? 'Account',
        raisedByRole: raiserIsVolunteer ? 'volunteer' : 'citizen',
        against,
      });
    });

    set({
      authRole: 'admin',
      admin: { signedIn: true, profile: adminProfileFromMe(me) },
      adminMetrics: mapMetrics(dash),
      verificationQueue: verifItems.map(mapAdminVerification),
      adminUsers: accounts.map(mapAdminUser),
      adminActions: actionItems.map((a) => mapAdminAction(a, a.admin_id ? accountMap.get(a.admin_id)?.full_name : undefined)),
      adminQualifications: quals.map(mapQualification),
      adminCertificates: [],
      requests,
      sosAlerts,
      safetyReports,
      disputes,
      settings: settingsRaw.length ? mapSettings(settingsRaw) : get().settings,
      settingItems: mapSettingItems(settingsRaw),
      notifications: notifRes.items.map((n) => mapNotification(n, 'admin')),
      institutions,
    });
    void adminId;
  };


  // ── Hydration / refresh helpers ───────────────────────────────────────

  const loadRole = async (role: Role, silent: boolean): Promise<void> => {
    if (!silent) set({ loading: true, syncError: null });
    else set({ syncing: true });
    try {
      const me = await api.get<MeResponse>('/auth/me');
      if (role === 'citizen') await loadCitizenData(me);
      else if (role === 'volunteer') await loadVolunteerData(me);
      else await loadAdminData(me);
      set({ lastSyncedAt: new Date().toISOString(), syncError: null });
    } finally {
      set({ loading: false, syncing: false });
    }
  };

  const hydrateFromSession = async (): Promise<Role | null> => {
    const me = await api.get<MeResponse>('/auth/me');
    const role = me.account.role;
    if (role === 'citizen') {
      // Seed the profile immediately so guards / shells can render while data loads.
      set({
        authRole: 'citizen',
        citizen: {
          signedIn: true,
          profile: mapCitizenProfile(me),
          verification: mapVerification(me.verification),
        },
      });
      await loadCitizenData(me);
      return 'citizen';
    }
    if (role === 'volunteer') {
      set({
        authRole: 'volunteer',
        volunteer: {
          ...get().volunteer,
          signedIn: true,
          profile: mapVolunteerProfile(me),
          verification: mapVerification(me.verification),
        },
      });
      await loadVolunteerData(me);
      return 'volunteer';
    }
    if (role === 'admin') {
      set({ authRole: 'admin', admin: { signedIn: true, profile: adminProfileFromMe(me) } });
      await loadAdminData(me);
      return 'admin';
    }
    return null;
  };

  const pollNow = async () => {
    const { authRole } = get();
    if (!authRole || pollInFlight) return;
    if (document.visibilityState !== 'visible') return;
    pollInFlight = true;
    try {
      await loadRole(authRole, true);
      // Refresh the admin audit log opportunistically (cheap, single page).
      if (authRole === 'admin') {
        try {
          const items = await api.get<Page<import('../lib/backend-types').AdminActionRead>>('/admin/actions', { page: 1, page_size: 50 });
          const names = new Map(get().adminUsers.map((u) => [u.id, u.name]));
          set({ adminActions: items.items.map((a) => mapAdminAction(a, a.admin_id ? names.get(a.admin_id) : undefined)) });
        } catch (err) {
          if (isAuthFailure(err)) throw err;
        }
      }
    } catch (err) {
      if (isAuthFailure(err)) {
        handleAuthFailure();
      } else {
        set({ syncError: errorMessage(err, 'Could not refresh data.') });
      }
    } finally {
      pollInFlight = false;
    }
  };

  // If the session disappears (e.g. refresh token rejected), clear local state.
  let hadSession = false;
  const syncSessionListener = (session: StoredSession | null) => {
    if (session) hadSession = true;
    else if (hadSession) {
      hadSession = false;
      if (get().authRole) resetLocal({ keepDraft: false });
    }
  };

  return {
    // ── initial state ────────────────────────────────────────────────
    authRole: null,
    bootstrapped: false,
    loading: false,
    syncing: false,
    realtimeConnected: false,
    lastSyncedAt: null,
    syncError: null,
    citizen: { ...EMPTY_CITIZEN, verification: { status: 'not_started' } },
    volunteer: {
      ...EMPTY_VOLUNTEER,
      profile: { ...EMPTY_VOLUNTEER_PROFILE },
      verification: { status: 'not_started' },
      ledger: [],
      badges: [],
      certificates: [],
    },
    admin: { ...EMPTY_ADMIN, profile: { ...EMPTY_ADMIN_PROFILE } },
    requests: [],
    offers: [],
    sosAlerts: [],
    notifications: [],
    trustedContacts: [],
    verificationQueue: [],
    safetyReports: [],
    disputes: [],
    adminUsers: [],
    adminActions: [],
    adminCertificates: [],
    settings: DEFAULT_SETTINGS,
    settingItems: [],
    adminMetrics: null,
    adminQualifications: [],
    institutions: [],
    rewards: [],
    leaderboard: [],
    leaderboardNote: '',
    awards: {},
    draft: typeof localStorage !== 'undefined' ? readDraft() : null,
    dismissedAlerts: typeof localStorage !== 'undefined' ? readDismissed() : [],
    pendingSosCategory: null,
    pendingSosDescription: null,

    // ── lifecycle ────────────────────────────────────────────────────
    bootstrap: () => {
      if (get().bootstrapped) return Promise.resolve();
      if (bootstrapPromise) return bootstrapPromise;
      bootstrapPromise = (async () => {
        if (getStoredSession()) {
          set({ loading: true });
          try {
            const role = await hydrateFromSession();
            if (role) {
              set({ bootstrapped: true });
              get().startSync();
              return;
            }
          } catch (err) {
            if (isAuthFailure(err)) handleAuthFailure();
            else set({ syncError: errorMessage(err, 'Could not reach the HelpX server.') });
          }
          set({ loading: false });
        }
        set({ bootstrapped: true });
      })().finally(() => {
        bootstrapPromise = null;
      });
      return bootstrapPromise;
    },

    refreshAll: async () => {
      await pollNow();
    },

    startSync: () => {
      if (!get().authRole) return;
      clearSyncHandles();
      hadSession = true;
      pollTimer = setInterval(() => {
        void pollNow();
      }, 10000);
      if (typeof window !== 'undefined') {
        const onFocus = () => void pollNow();
        const onVisible = () => {
          if (document.visibilityState === 'visible') void pollNow();
        };
        window.addEventListener('focus', onFocus);
        document.addEventListener('visibilitychange', onVisible);
        removeFocusListener = () => window.removeEventListener('focus', onFocus);
        removeVisibilityListener = () => document.removeEventListener('visibilitychange', onVisible);
      }
      stopHeartbeatFn = startHeartbeat({
        getToken: () => getAccessToken(),
        onStatus: (connected) => {
          if (get().realtimeConnected !== connected) set({ realtimeConnected: connected });
        },
      });
    },

    stopSync: () => {
      clearSyncHandles();
      set({ realtimeConnected: false });
    },

    loadInstitutions: async () => {
      const institutions = await loadInstitutionsInto();
      set({ institutions });
    },

    loadVolunteerRequestDetail: async (requestId: string) => {
      try {
        const detail = await api.get<NearbyRequestDetailRead>(`/volunteer/requests/${requestId}`);
        const myId = get().volunteer.profile.id;
        const mapped = mapNearbyRequest(detail);
        set((state) => {
          const others = state.requests.filter((r) => r.id !== requestId || r.source === 'task');
          const existing = state.requests.find((r) => r.id === requestId && r.source !== 'task');
          const merged: HelpRequest = {
            ...(existing ?? {}),
            ...mapped,
            // Keep store-managed fields that the nearby detail endpoint doesn't include.
            citizenName: existing?.citizenName ?? mapped.citizenName,
            citizenShort: existing?.citizenShort ?? mapped.citizenShort,
            source: 'feed',
          } as HelpRequest;
          const offers = state.offers.filter((o) => o.requestId !== requestId || o.volunteerId !== myId);
          if (detail.my_offer) {
            offers.push(offerFromOwn(detail.my_offer, myId, state.volunteer.profile));
          }
          return { requests: [...others, merged], offers };
        });
      } catch (err) {
        if (isAuthFailure(err)) handleAuthFailure();
      }
    },

    loadAdminRequestDetail: async (requestId: string) => {
      try {
        const detail = await api.get<RequestRead>(`/admin/requests/${requestId}`);
        const events = await safe(api.get<RequestEventRead[]>(`/admin/requests/${requestId}/events`), [] as RequestEventRead[]);
        const existing = get().requests.find((r) => r.id === requestId);
        if (existing) {
          const timeline = events.length ? events.map(mapEvent) : existing.timeline;
          set((state) => ({
            requests: state.requests.map((r) => (r.id === requestId ? { ...r, timeline } : r)),
          }));
        }
        void detail;
      } catch (err) {
        if (isAuthFailure(err)) handleAuthFailure();
      }
    },

    // ── auth ─────────────────────────────────────────────────────────
    signIn: async (email, password) => {
      try {
        const pair: TokenPair = await loginRequest(email.trim(), password);
        saveTokens(pair);
        hadSession = true;
        const role = await hydrateFromSession();
        if (!role) {
          await logoutRequest();
          handleAuthFailure();
          return { ok: false, error: 'This account type is not supported in the HelpX web app.' };
        }
        get().startSync();
        return { ok: true, data: role };
      } catch (err) {
        setStoredSession(null);
        return errorResult(err, 'Sign in failed.');
      }
    },

    registerCitizen: async (input) => {
      try {
        const res = await apiFetchPublic<AuthSessionResponse>('/auth/register', {
          role: 'citizen',
          full_name: input.fullName.trim(),
          email: input.email.trim().toLowerCase(),
          password: input.password,
          phone: input.phone?.trim() || undefined,
          preferred_language: input.preferredLanguage || 'en',
          date_of_birth: input.dateOfBirth || undefined,
          locality: input.locality?.trim() || undefined,
          city: input.city?.trim() || undefined,
          state: input.state?.trim() || undefined,
        });
        saveTokens(res.tokens);
        hadSession = true;
        await hydrateFromSession();
        get().startSync();
        return { ok: true, data: 'citizen' };
      } catch (err) {
        return errorResult(err, 'Could not create your account.');
      }
    },

    registerVolunteer: async (input) => {
      try {
        const res = await apiFetchPublic<AuthSessionResponse>('/auth/register', {
          role: 'volunteer',
          full_name: input.fullName.trim(),
          email: input.email.trim().toLowerCase(),
          password: input.password,
          phone: input.phone?.trim() || undefined,
          preferred_language: input.preferredLanguage || 'en',
          volunteer_type: input.volunteerType,
          date_of_birth: input.dateOfBirth,
          institution_id: input.institutionId || undefined,
          guardian_consent: input.guardianConsent ?? false,
          guardian_contact: input.guardianContact?.trim() || undefined,
          city: input.city?.trim() || undefined,
          languages: input.languages && input.languages.length ? input.languages : undefined,
        });
        saveTokens(res.tokens);
        hadSession = true;
        await hydrateFromSession();
        get().startSync();
        return { ok: true, data: 'volunteer' };
      } catch (err) {
        return errorResult(err, 'Could not create your volunteer account.');
      }
    },

    signOutCitizen: async () => {
      get().stopSync();
      await logoutRequest();
      setStoredSession(null);
      resetLocal({ keepDraft: false });
    },

    signOutVolunteer: async () => {
      get().stopSync();
      await logoutRequest();
      setStoredSession(null);
      resetLocal({ keepDraft: false });
    },

    adminLogout: async () => {
      get().stopSync();
      await logoutRequest();
      setStoredSession(null);
      resetLocal({ keepDraft: false });
    },

    requestAccountDeletion: async () => {
      try {
        await api.post<AccountDeletionStatus>('/auth/account/deletion', { confirm: true });
        get().stopSync();
        await logoutRequest();
        setStoredSession(null);
        resetLocal({ keepDraft: false });
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not schedule account deletion.');
      }
    },

    // ── profiles ─────────────────────────────────────────────────────
    updateCitizenProfile: async (partial) => {
      try {
        const body: Record<string, unknown> = {};
        if (partial.name !== undefined) body.full_name = partial.name.trim();
        if (partial.language !== undefined) body.preferred_language = languageCode(partial.language);
        if (partial.dateOfBirth !== undefined) body.date_of_birth = partial.dateOfBirth || null;
        if (partial.area !== undefined) body.locality = partial.area.trim();
        if (partial.city !== undefined) body.city = partial.city.trim();
        if (partial.state !== undefined) body.state = partial.state?.trim() || null;
        if (partial.largerText !== undefined) {
          const largerText = partial.largerText === true;
          set((state) => ({ citizen: { ...state.citizen, profile: { ...state.citizen.profile, largerText } } }));
        }
        if (Object.keys(body).length > 0) {
          await api.patch<MeResponse>('/auth/me', body);
          const me = await api.get<MeResponse>('/auth/me');
          set((state) => ({
            citizen: {
              ...state.citizen,
              profile: { ...mapCitizenProfile(me), largerText: state.citizen.profile.largerText },
            },
          }));
        }
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not save your profile.');
      }
    },

    updateVolunteerProfile: async (partial) => {
      try {
        const body: Record<string, unknown> = {};
        if (partial.available !== undefined) body.is_available = partial.available;
        if (partial.serviceRadiusKm !== undefined) body.service_radius_km = partial.serviceRadiusKm;
        if (partial.preferredCategories !== undefined) body.preferred_category_slugs = partial.preferredCategories;
        if (partial.city !== undefined) body.city = partial.city.trim();
        if (partial.languages !== undefined) body.languages = partial.languages.map(languageCode);
        if (partial.sosOptIn !== undefined) body.sos_opt_in = partial.sosOptIn;
        if (partial.leaderboardOptIn !== undefined) body.leaderboard_opt_in = partial.leaderboardOptIn;
        if (Object.keys(body).length > 0) {
          await api.patch('/volunteer/profile', body);
        }
        if (partial.skills !== undefined) {
          if (partial.skills.length === 0) {
            return { ok: false, error: 'Keep at least one skill selected.' };
          }
          await api.put('/volunteer/skills', { skill_codes: partial.skills });
        }
        // Name and preferred language live on the account record.
        const accountBody: Record<string, unknown> = {};
        if (partial.name !== undefined && partial.name.trim()) accountBody.full_name = partial.name.trim();
        if (partial.language !== undefined) accountBody.preferred_language = languageCode(partial.language);
        if (Object.keys(accountBody).length > 0) {
          await api.patch('/auth/me', accountBody);
        }
        if (Object.keys(body).length > 0 || partial.skills !== undefined || Object.keys(accountBody).length > 0) {
          await loadRole('volunteer', true);
        }
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not save your volunteer profile.');
      }
    },

    toggleAvailability: async () => {
      const current = get().volunteer.profile.available;
      try {
        await api.patch('/volunteer/profile', { is_available: !current });
        set((state) => ({
          volunteer: { ...state.volunteer, profile: { ...state.volunteer.profile, available: !current } },
        }));
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not change your availability.');
      }
    },

    addQualification: async (title, issuer, qualificationType) => {
      try {
        if (title.trim().length < 2) return { ok: false, error: 'Enter the qualification title.' };
        await api.post('/volunteer/qualifications', {
          qualification_type: qualificationType || 'first_aid',
          title: title.trim(),
          issuing_body: issuer.trim() || null,
        });
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not submit the qualification.');
      }
    },

    // ── verification ─────────────────────────────────────────────────
    submitMyVerification: async (input) => {
      try {
        if (!input.files || input.files.length === 0) {
          return { ok: false, error: 'Choose at least one document (JPEG, PNG or PDF).' };
        }
        const draft = await api.post<VerificationRead>('/verifications/me', {
          document_type: input.documentType,
          guardian_consent: input.guardianConsent,
          guardian_contact: input.guardianContact?.trim() || undefined,
        });
        for (const file of input.files) {
          const ticket = await api.post<DocumentUploadTicket>(`/verifications/${draft.id}/documents/upload-url`, {
            document_type: input.documentType,
            filename: file.name,
            content_type: file.type,
            size_bytes: file.size,
          });
          await uploadToTicket(ticket, file);
          await api.post<DocumentRead>(`/verifications/documents/${ticket.document_id}/complete`, {});
        }
        await api.post<VerificationRead>(`/verifications/${draft.id}/submit`, {});
        const role = get().authRole;
        if (role) await loadRole(role, true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not submit your verification.');
      }
    },

    // ── trusted contacts ─────────────────────────────────────────────
    addTrustedContact: async (contact) => {
      try {
        if (contact.name.trim().length < 2) return { ok: false, error: 'Enter the contact’s name.' };
        const phone = contact.phone.replace(/[\s-]/g, '');
        if (phone.length < 6) return { ok: false, error: 'Enter a valid phone number.' };
        await api.post('/trusted-contacts', {
          name: contact.name.trim(),
          phone,
          relationship_label: contact.relation.trim() || null,
          notify_on_sos: contact.notifyOnSos,
        });
        const list = await api.get<TrustedContactRead[]>('/trusted-contacts');
        set({ trustedContacts: list.map(mapTrustedContact) });
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not add the contact.');
      }
    },

    updateTrustedContact: async (id, partial) => {
      try {
        const body: Record<string, unknown> = {};
        if (partial.name !== undefined) body.name = partial.name.trim();
        if (partial.relation !== undefined) body.relationship_label = partial.relation.trim() || null;
        if (partial.notifyOnSos !== undefined) body.notify_on_sos = partial.notifyOnSos;
        if (Object.keys(body).length > 0) await api.patch(`/trusted-contacts/${id}`, body);
        const list = await api.get<TrustedContactRead[]>('/trusted-contacts');
        set({ trustedContacts: list.map(mapTrustedContact) });
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not update the contact.');
      }
    },

    removeTrustedContact: async (id) => {
      try {
        await api.del(`/trusted-contacts/${id}`);
        set((state) => ({ trustedContacts: state.trustedContacts.filter((c) => c.id !== id) }));
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not remove the contact.');
      }
    },

    // ── citizen requests ─────────────────────────────────────────────
    saveDraft: (draft) => {
      persistDraft(draft);
      set({ draft });
    },

    patchDraft: (partial) => {
      const d = get().draft;
      if (!d) return;
      const next = { ...d, ...partial };
      persistDraft(next);
      set({ draft: next });
    },

    clearDraft: () => {
      persistDraft(null);
      set({ draft: null });
    },

    createRequestFromDraft: async () => {
      const d = get().draft;
      if (!d) return { ok: false, error: 'No request draft found.' };
      if (d.category === 'medical_emergency') {
        return { ok: false, error: 'Medical emergencies must use SOS.' };
      }
      const description = d.description.trim();
      if (description.length < 10) {
        return { ok: false, error: 'Please describe what you need in at least 10 characters.' };
      }
      const def = getCategory(d.category);
      const title = (d.title?.trim() || draftTitle(d.category, description)).slice(0, 140);
      if (title.length < 3) {
        return { ok: false, error: 'Please add a short title for your request.' };
      }
      const priority = d.priority ?? def.minPriority;
      let urgency: Urgency = d.urgency ?? (priority === 'high' ? 'high' : priority === 'medium' ? 'normal' : 'low');
      if (priority === 'high' && (urgency === 'low' || urgency === 'normal')) urgency = 'high';
      const whenNeeded: 'immediate' | 'scheduled' = d.when === 'scheduled' ? 'scheduled' : 'immediate';
      let scheduledFor: string | undefined;
      if (whenNeeded === 'scheduled') {
        const ts = d.scheduledAt ? new Date(d.scheduledAt).getTime() : NaN;
        if (!Number.isFinite(ts)) return { ok: false, error: 'Please choose a date and time for your scheduled request.' };
        if (ts <= Date.now()) return { ok: false, error: 'Choose a time in the future for your scheduled request.' };
        scheduledFor = new Date(ts).toISOString();
      }
      try {
        const body: Record<string, unknown> = {
          title,
          description,
          category_slug: d.category,
          subcategory: d.subcategory || null,
          urgency,
          when_needed: whenNeeded,
          scheduled_for: scheduledFor ?? null,
          additional_instructions: d.additionalInstructions?.trim() || null,
          location: {
            latitude: d.lat,
            longitude: d.lng,
            address_line: d.address?.trim() || null,
            area_label: d.area || null,
            city: get().citizen.profile.city || null,
            state: get().citizen.profile.state || null,
          },
          submit: true,
          ai_classification_id: d.ai?.classificationId ?? null,
        };
        const created = await api.post<RequestRead>('/requests', body);
        persistDraft(null);
        set({ draft: null });
        void pollNow();
        return { ok: true, data: created.id };
      } catch (err) {
        return errorResult(err, 'Could not post your request.');
      }
    },

    selectOffer: async (requestId, offerId) => {
      try {
        await api.post(`/requests/${requestId}/select-volunteer`, { offer_id: offerId });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not confirm this volunteer.');
      }
    },

    confirmCompletionByCitizen: async (requestId) => {
      try {
        await api.post(`/requests/${requestId}/confirm-completion`, {});
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not confirm completion.');
      }
    },

    submitCitizenFeedback: async (requestId, rating, comment, safetyFlag, safetyDetail) => {
      try {
        const canRate = [1, 2, 3, 4, 5].includes(Math.round(rating));
        await api.post(`/requests/${requestId}/feedback`, {
          rating: canRate ? Math.round(rating) : 5,
          comment: comment.trim() || null,
          safety_issue_flag: Boolean(safetyFlag),
        });
        if (safetyFlag && safetyDetail && safetyDetail.trim().length >= 10) {
          try {
            await api.post('/safety/reports', {
              request_id: requestId,
              category: 'safety_concern',
              description: safetyDetail.trim(),
              severity: 'medium',
            });
          } catch {
            /* the feedback (and its automatic safety flag) was already saved */
          }
        }
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not submit your feedback.');
      }
    },

    cancelCitizenRequest: async (requestId, reason) => {
      try {
        const trimmed = reason.trim();
        if (trimmed.length < 5) return { ok: false, error: 'Please give a short reason (at least 5 characters).' };
        await api.post(`/requests/${requestId}/cancel`, { reason: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not cancel the request.');
      }
    },

    reportConcern: async (input) => {
      try {
        const description = input.description.trim();
        if (description.length < 10) return { ok: false, error: 'Please describe the concern in at least 10 characters.' };
        const category = SAFETY_CATEGORY_VALUES.includes(input.category) ? input.category : 'safety_concern';
        const report = await api.post<SafetyReportRead>('/safety/reports', {
          reported_account_id: input.reportedAccountId || null,
          request_id: input.requestId || null,
          assignment_id: input.assignmentId || null,
          category,
          description,
          severity: input.severity || 'medium',
        });
        void pollNow();
        return { ok: true, data: report.id };
      } catch (err) {
        return errorResult(err, 'Could not submit the report.');
      }
    },

    createDispute: async (requestId, reason) => {
      try {
        const trimmed = reason.trim();
        if (trimmed.length < 10) return { ok: false, error: 'Please explain the issue in at least 10 characters.' };
        await api.post(`/requests/${requestId}/dispute`, { reason: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not open the dispute.');
      }
    },

    // ── SOS ──────────────────────────────────────────────────────────
    createSos: async (input) => {
      try {
        const profile = get().citizen.profile;
        const draft = get().draft;
        const known = AREAS.find((a) => profile.area && a.name.toLowerCase() === profile.area.toLowerCase());
        const fallback = known ?? AREAS[0];
        const lat = draft?.lat ?? fallback.lat;
        const lng = draft?.lng ?? fallback.lng;
        const areaLabel = draft?.area || profile.area || fallback.name;
        const addressText =
          (draft?.address && draft.address.trim()) || `${profile.area || fallback.name}, ${profile.city || 'New Delhi'}`;
        const created = await api.post<SosRead>('/sos', {
          category: input.category,
          description: input.description?.trim() || null,
          latitude: lat,
          longitude: lng,
          address_text: addressText,
          consent_given: true,
        });
        void pollNow();
        return { ok: true, data: created.id };
      } catch (err) {
        return errorResult(err, 'Could not send the SOS alert.');
      }
    },

    acknowledgeSos: async (recipientIdOrSosId) => {
      try {
        const alert = get().sosAlerts.find((a) => a.recipientId === recipientIdOrSosId) ?? get().sosAlerts.find((a) => a.id === recipientIdOrSosId);
        const recipientId = alert?.recipientId ?? recipientIdOrSosId;
        await api.post<SosAcknowledgeResponse>(`/sos/recipients/${recipientId}/acknowledge`, {});
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not acknowledge the SOS.');
      }
    },

    cancelSos: async (sosId) => {
      try {
        await api.post(`/sos/${sosId}/cancel`, {});
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not cancel the SOS.');
      }
    },

    adminResolveSos: async (sosId, note) => {
      try {
        const trimmed = note.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Add a short outcome note (at least 3 characters).' };
        await api.post(`/admin/sos/${sosId}/resolve`, { outcome_note: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not resolve the SOS.');
      }
    },

    adminMarkAuthorities: async (sosId, note) => {
      try {
        const trimmed = note.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Add a short note about the official response (at least 3 characters).' };
        await api.post(`/admin/sos/${sosId}/escalate`, { note: trimmed, authorities_notified: true });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not record the escalation.');
      }
    },

    adminEscalateSos: async (sosId, note, authoritiesNotified) => {
      try {
        const trimmed = note.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Add a short note (at least 3 characters).' };
        await api.post(`/admin/sos/${sosId}/escalate`, { note: trimmed, authorities_notified: authoritiesNotified });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not escalate the SOS.');
      }
    },

    // ── volunteer offers & tasks ─────────────────────────────────────
    expressInterest: async (requestId, note) => {
      try {
        const offer = await api.post<OfferRead>(`/volunteer/requests/${requestId}/offers`, {
          message: note.trim() || null,
        });
        await loadRole('volunteer', true);
        return { ok: true, data: offer.id };
      } catch (err) {
        return errorResult(err, 'Could not send your offer.');
      }
    },

    withdrawOffer: async (offerId) => {
      try {
        let realId = offerId;
        if (offerId.startsWith('self-')) {
          const requestId = offerId.slice(5);
          const detail = await api.get<NearbyRequestDetailRead>(`/volunteer/requests/${requestId}`);
          realId = detail.my_offer?.id ?? '';
        }
        if (!realId) return { ok: false, error: 'No active offer to withdraw.' };
        await api.del(`/volunteer/offers/${realId}`);
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not withdraw your offer.');
      }
    },

    startTask: async (requestId) => {
      try {
        const taskId = get().requests.find((r) => r.id === requestId && r.taskId)?.taskId;
        if (!taskId) return { ok: false, error: 'Task not found.' };
        await api.post(`/volunteer/tasks/${taskId}/start`, {});
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not start the task.');
      }
    },

    addTaskProof: async (requestId, proof) => {
      try {
        const taskId = get().requests.find((r) => r.id === requestId && r.taskId)?.taskId;
        if (!taskId) return { ok: false, error: 'Task not found.' };
        const file = proof.file;
        const ticket = await api.post<ProofUploadTicket>(`/volunteer/tasks/${taskId}/proofs/upload-url`, {
          content_type: file.type,
          filename: file.name,
          size_bytes: file.size,
          caption: proof.caption?.trim() || null,
        });
        await uploadToTicket(ticket, file);
        await api.post(`/volunteer/tasks/${taskId}/proofs/${ticket.proof_id}/complete`, {});
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not upload the proof photo.');
      }
    },

    finishTask: async (requestId, note) => {
      try {
        const taskId = get().requests.find((r) => r.id === requestId && r.taskId)?.taskId;
        if (!taskId) return { ok: false, error: 'Task not found.' };
        await api.post(`/volunteer/tasks/${taskId}/finish`, { note: note.trim() || null });
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not mark the task as finished.');
      }
    },

    cancelVolunteerTask: async (requestId, reason) => {
      try {
        const taskId = get().requests.find((r) => r.id === requestId && r.taskId)?.taskId;
        if (!taskId) return { ok: false, error: 'Task not found.' };
        const trimmed = reason.trim();
        if (trimmed.length < 5) return { ok: false, error: 'Please give a short reason (at least 5 characters).' };
        await api.post(`/volunteer/tasks/${taskId}/cancel`, { reason: trimmed });
        await loadRole('volunteer', true);
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not cancel the task.');
      }
    },

    // ── rewards & notifications ──────────────────────────────────────
    redeemCertificate: async (defIdOrCode) => {
      try {
        const def = get().rewards.find((r) => r.id === defIdOrCode || r.code === defIdOrCode);
        const code = def?.code ?? defIdOrCode;
        const cert = await api.post<CertificateRead>(`/volunteer/rewards/${encodeURIComponent(code)}/redeem`, {});
        await loadRole('volunteer', true);
        return { ok: true, data: mapCertificate(cert) };
      } catch (err) {
        return errorResult(err, 'Could not redeem this reward.');
      }
    },

    markNotificationRead: async (id) => {
      try {
        await api.post(`/notifications/${id}/read`, {});
        set((state) => ({
          notifications: state.notifications.map((n) => (n.id === id ? { ...n, read: true } : n)),
        }));
      } catch (err) {
        if (isAuthFailure(err)) handleAuthFailure();
      }
    },

    markAllRead: async (audience) => {
      try {
        await api.post('/notifications/read-all', {});
        set((state) => ({
          notifications: state.notifications.map((n) => (n.audience === audience ? { ...n, read: true } : n)),
        }));
      } catch (err) {
        if (isAuthFailure(err)) handleAuthFailure();
      }
    },

    // ── admin ────────────────────────────────────────────────────────
    adminDecideVerification: async (id, decision, note) => {
      try {
        const backendDecision = decision === 'approved' ? 'approve' : decision === 'rejected' ? 'reject' : 'request_resubmission';
        const trimmed = note.trim();
        if ((decision === 'rejected' || decision === 'resubmission_requested') && trimmed.length < 3) {
          return { ok: false, error: 'Please add a short note explaining the decision.' };
        }
        await api.post(`/admin/verifications/${id}/decision`, {
          decision: backendDecision,
          reason: trimmed || (decision === 'approved' ? 'Documents verified.' : null),
        });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not record the verification decision.');
      }
    },

    adminRevokeVerification: async (id, reason) => {
      try {
        if (reason.trim().length < 3) return { ok: false, error: 'Add a short reason.' };
        await api.post(`/admin/verifications/${id}/revoke`, { reason: reason.trim() });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not revoke the verification.');
      }
    },

    adminResolveReport: async (id, status, note, suspendReported) => {
      try {
        const trimmed = note.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Add a short resolution note (at least 3 characters).' };
        await api.post(`/admin/safety-reports/${id}/resolve`, {
          status,
          resolution_note: trimmed,
          suspend_reported_account: Boolean(suspendReported),
          suspend_reason: suspendReported ? trimmed : undefined,
        });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not resolve the report.');
      }
    },

    adminResolveDispute: async (id, outcome, note) => {
      try {
        const trimmed = note.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Add a short resolution note (at least 3 characters).' };
        await api.post(`/admin/disputes/${id}/resolve`, { outcome, resolution_note: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not resolve the dispute.');
      }
    },

    adminSuspendUser: async (id, reason, hours) => {
      try {
        const trimmed = reason.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Give a short reason (at least 3 characters).' };
        await api.post(`/admin/accounts/${id}/suspend`, {
          reason: trimmed,
          suspend_for_hours: hours && hours > 0 ? Math.floor(hours) : null,
        });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not suspend the account.');
      }
    },

    adminRestoreUser: async (id, reason) => {
      try {
        const trimmed = reason.trim();
        if (trimmed.length < 3) return { ok: false, error: 'Give a short reason (at least 3 characters).' };
        await api.post(`/admin/accounts/${id}/restore`, { reason: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not restore the account.');
      }
    },

    adminUpdateSettings: async (partial) => {
      const keyMap: Record<string, string> = {
        defaultMatchingRadiusKm: 'matching_radius_km',
        maxMatchingRadiusKm: 'max_matching_radius_km',
        sosRadiusKm: 'sos_radius_km',
        requestExpiryHours: 'request_expiry_hours',
        bonusFiveStars: 'points_feedback_bonus_5',
        bonusFourStars: 'points_feedback_bonus_4',
        outboxMaxAttempts: 'outbox_max_attempts',
        taskProofRequired: 'task_proof_required',
        sosAckTimeoutSeconds: 'sos_ack_timeout_seconds',
        officialEmergencyNumber: 'default_official_emergency_number',
        pointsBase: 'points_base',
        pointsDifficultyMedium: 'points_difficulty_medium',
        pointsDifficultyHigh: 'points_difficulty_high',
        pointsTaskCap: 'points_task_cap',
        broadcastLimit: 'request_broadcast_limit',
        maxActiveTasksPerVolunteer: 'max_active_tasks_per_volunteer',
        leaderboardMinTasks: 'leaderboard_min_tasks',
      };
      const current = get().settings as unknown as Record<string, unknown>;
      const entries = Object.entries(partial).filter(([k, v]) => {
        if (!(k in keyMap) || v === undefined) return false;
        return current[k] !== v;
      });
      if (entries.length === 0) return { ok: true };
      try {
        for (const [viewKey, value] of entries) {
          const backendKey = keyMap[viewKey];
          await api.patch(`/admin/settings/${backendKey}`, { value });
        }
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not save the setting.');
      }
    },

    adminAdjustPoints: async (userId, delta, reason) => {
      try {
        const trimmed = reason.trim();
        if (!Number.isInteger(delta) || delta === 0) return { ok: false, error: 'Enter a non-zero whole number of points.' };
        if (Math.abs(delta) > 10000) return { ok: false, error: 'Adjustments are limited to ±10,000 points.' };
        if (trimmed.length < 3) return { ok: false, error: 'Give a short reason (at least 3 characters).' };
        await api.post(`/admin/volunteers/${userId}/points/adjust`, { points: delta, reason: trimmed });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not adjust points.');
      }
    },

    adminDecideQualification: async (id, decision, note) => {
      try {
        const trimmed = note.trim();
        if (decision === 'reject' && trimmed.length < 3) return { ok: false, error: 'Add a short note explaining the rejection.' };
        await api.post(`/admin/qualifications/${id}/review`, { decision, note: trimmed || null });
        void pollNow();
        return { ok: true };
      } catch (err) {
        return errorResult(err, 'Could not review the qualification.');
      }
    },

    adminPreviewMatching: async (requestId, radiusKm) => {
      try {
        const raw = await api.get<import('../lib/backend-types').MatchingPreviewRead>(`/admin/requests/${requestId}/matching`, {
          radius_km: radiusKm,
        });
        return { ok: true, data: raw.candidates.map(mapCandidate) };
      } catch (err) {
        return errorResult(err, 'Could not load matching candidates.');
      }
    },

    // ── local UI helpers ─────────────────────────────────────────────
    setPendingSos: (category, description) => {
      set({ pendingSosCategory: category, pendingSosDescription: description ?? null });
    },

    dismissAlert: (key) => {
      const next = [...get().dismissedAlerts.filter((k) => k !== key), key];
      persistDismissed(next);
      set({ dismissedAlerts: next });
    },
  };
});

// Small helper kept outside the store to keep the register flow explicit.
async function apiFetchPublic<T>(path: string, body: unknown): Promise<T> {
  const { apiFetch } = await import('../lib/api');
  return apiFetch<T>(path, { method: 'POST', body, auth: false });
}

function offerFromOwn(o: OfferRead, myId: string, profile: VolunteerProfile): Offer {
  return {
    id: o.id,
    requestId: o.request_id,
    volunteerId: myId,
    volunteerName: profile.name,
    initials: profile.initials,
    color: colorFor(myId),
    rating: profile.rating,
    ratingCount: profile.ratingCount,
    tasksCompleted: profile.tasksCompleted,
    skills: profile.skills,
    verifiedQualifications: profile.qualifications.filter((q) => q.status === 'approved').map((q) => q.title),
    message: o.message ?? undefined,
    status: mapOfferStatus(o.status),
    createdAt: o.created_at,
    volunteerCode: profile.volunteerCode,
    accountType: profile.accountType,
    isSelf: true,
  };
}

// ── Store wiring: update `request` payloads with the AI classification helper ──
export function draftSuggestionFromForm(category: RequestDraft['category'], patch: Partial<RequestDraft>) {
  const current = useAppStore.getState().draft;
  if (!current) return;
  void current;
  void category;
  void patch;
}
