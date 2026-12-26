export type Role = 'citizen' | 'volunteer' | 'admin';
export type Priority = 'low' | 'medium' | 'high';
/** Backend urgency values. */
export type Urgency = 'low' | 'normal' | 'high' | 'critical';

/** Normalised view-model statuses (backend request statuses are mapped onto these). */
export type RequestStatus =
  | 'open'
  | 'offers'
  | 'assigned'
  | 'in_progress'
  | 'awaiting_confirmation'
  | 'completed'
  | 'cancelled'
  | 'expired'
  | 'disputed';

/** Backend category slugs (GET /api/v1/categories). */
export type CategoryId =
  | 'medical_emergency'
  | 'daily_assistance'
  | 'elderly_assistance'
  | 'educational_support'
  | 'digital_literacy'
  | 'grocery_household'
  | 'accessibility_assistance'
  | 'navigation_travel'
  | 'safe_accompaniment'
  | 'specialized_services'
  | 'other';

export type SosCategory = 'medical' | 'fire' | 'personal_safety' | 'accident' | 'other';
export type SosStatus = 'alerting' | 'acknowledged' | 'escalated' | 'resolved' | 'canceled' | 'expired';

export type VerificationStatus =
  | 'not_started'
  | 'draft'
  | 'pending'
  | 'resubmission_requested'
  | 'approved'
  | 'rejected'
  | 'revoked'
  | 'expired';

export interface CategoryDef {
  id: CategoryId;
  label: string;
  short: string;
  description: string;
  minPriority: Priority;
  /** Difficulty-based base points (the backend awards points from settings, not from this number). */
  basePoints: number;
  /** View labels of skills that help with this category. */
  skills: string[];
  tone: 'emerald' | 'amber' | 'sky' | 'violet' | 'rose' | 'teal' | 'orange' | 'lime';
  emergency?: boolean;
  requiredSkills?: string[];
  requiredQualifications?: string[];
}

export interface SkillDef {
  code: string;
  name: string;
  description?: string | null;
  requiresQualification: boolean;
  qualificationType?: string | null;
}

export interface Institution {
  id: string;
  name: string;
  institutionType: string;
  city?: string | null;
  state?: string | null;
}

export interface AreaDef {
  name: string;
  lat: number;
  lng: number;
}

export interface OfferVolunteer {
  id: string;
  name: string;
  firstName?: string;
  initials: string;
  color: string;
  rating: number;
  ratingCount?: number;
  tasksCompleted: number;
  skills: string[];
  verifiedQualifications?: string[];
  code: string;
  accountType: 'adult' | 'student';
  isMinor?: boolean;
  /** Optional public-profile extras (not always provided by the backend). */
  bio?: string;
  languages?: string[];
  distanceKm?: number;
}

export interface AiSuggestion {
  category: CategoryId;
  priority: Priority;
  urgency: Urgency;
  confidence: number;
  summary: string;
  skills: string[];
  risks: string[];
  professionalAssistance: boolean;
  safetyNote: string;
  emergency: boolean;
  sosCategory?: SosCategory;
  source: 'rules' | 'backend';
  classificationId?: string;
  clarificationQuestion?: string | null;
  fallbackUsed?: boolean;
}

export interface RequestDraft {
  category: CategoryId;
  description: string;
  when: 'now' | 'scheduled';
  scheduledAt: string;
  area: string;
  address: string;
  lat: number;
  lng: number;
  title?: string;
  priority?: Priority;
  urgency?: Urgency;
  skills?: string[];
  ai?: AiSuggestion;
  additionalInstructions?: string;
  subcategory?: string;
  /** Citizen consent for the volunteer to take a photo as proof of completion. */
  photoProofConsent?: boolean;
}

export interface RequestEvent {
  id: string;
  at: string;
  label: string;
  detail?: string;
  actor: 'citizen' | 'volunteer' | 'system' | 'admin';
}

export interface Proof {
  id: string;
  fileName: string;
  contentType: string;
  url?: string | null;
  addedAt: string;
  caption?: string | null;
  scanStatus?: string;
}

export interface HelpRequest {
  id: string;
  title: string;
  description: string;
  category: CategoryId;
  subcategory?: string | null;
  priority: Priority;
  urgency: Urgency;
  status: RequestStatus;
  createdAt: string;
  scheduledFor?: string | null;
  whenNeeded?: 'immediate' | 'scheduled';
  area: string;
  exactAddress: string;
  lat: number;
  lng: number;
  distanceKm?: number;
  citizenId: string;
  citizenName: string;
  citizenShort: string;
  citizenPhone?: string;
  ai?: AiSuggestion;
  volunteerId?: string;
  volunteer?: OfferVolunteer;
  /** Assignment (task) id once a volunteer is confirmed. */
  taskId?: string;
  pointsValue: number;
  proofs: Proof[];
  completionNote?: string;
  rating?: number;
  feedback?: string;
  safetyFlag?: boolean;
  bonusAwarded?: number;
  basePointsAwarded?: number;
  completedAt?: string;
  cancelledReason?: string;
  timeline: RequestEvent[];
  source: 'citizen' | 'feed' | 'task' | 'admin';
  offerCount?: number;
  expiresAt?: string | null;
  additionalInstructions?: string | null;
  requiredSkills?: string[];
  requiredQualifications?: string[];
  eligibility?: { eligible: boolean; reasons: string[] };
  myOfferStatus?: OfferStatus | null;
  emergencyGuidance?: string | null;
  hasExactAddress?: boolean;
  feedbackSubmitted?: boolean;
  /** Citizen consent for the volunteer to take a photo as proof of completion. */
  photoProofConsent?: boolean;
  durationMinutes?: number | null;
  startedAt?: string | null;
  finishedAt?: string | null;
}

export type OfferStatus = 'pending' | 'selected' | 'declined' | 'withdrawn' | 'expired';

export interface Offer {
  id: string;
  requestId: string;
  volunteerId: string;
  volunteerName: string;
  initials: string;
  color: string;
  rating: number;
  ratingCount: number;
  tasksCompleted: number;
  skills: string[];
  verifiedQualifications: string[];
  message?: string;
  status: OfferStatus;
  createdAt: string;
  volunteerCode?: string;
  accountType?: 'adult' | 'student';
  isMinor?: boolean;
  isSelf?: boolean;
}

export type AlertRecipientStatus = 'queued' | 'sent' | 'failed' | 'invalid_token' | 'acknowledged' | 'expired';

export interface SosRecipient {
  recipientId: string;
  volunteerId: string;
  name: string;
  initials: string;
  volunteerCode?: string | null;
  distanceKm?: number | null;
  status: AlertRecipientStatus;
  isSelf?: boolean;
}

export interface SosAlert {
  id: string;
  citizenId: string;
  citizenName: string;
  citizenPhone?: string | null;
  category: SosCategory;
  description?: string;
  area: string;
  exactAddress: string;
  lat: number;
  lng: number;
  createdAt: string;
  status: SosStatus;
  acknowledgedBy?: string;
  acknowledgedAt?: string;
  resolvedAt?: string;
  canceledAt?: string;
  outcomeNote?: string;
  escalatedAt?: string;
  authoritiesNotified: boolean;
  authoritiesNote?: string;
  authoritiesAt?: string;
  recipients: SosRecipient[];
  /** Set when the SOS came from the volunteer alert feed. */
  recipientId?: string;
  recipientStatus?: AlertRecipientStatus;
  alertsQueued?: number;
  /** True when the signed-in citizen raised this SOS. */
  isSelfCitizen?: boolean;
  officialEmergencyNumber?: string;
}

export interface AppNotification {
  id: string;
  audience: 'citizen' | 'volunteer' | 'admin';
  kind: 'sos' | 'task' | 'offer' | 'points' | 'verification' | 'safety' | 'system';
  type: string;
  title: string;
  body: string;
  at: string;
  read: boolean;
  link?: string;
}

export interface TrustedContact {
  id: string;
  name: string;
  relation: string;
  phone: string;
  notifyOnSos: boolean;
}

export interface VerificationDocument {
  id: string;
  documentType: string;
  fileName?: string | null;
  contentType?: string | null;
  sizeBytes?: number | null;
  scanStatus?: string | null;
  uploadedAt?: string | null;
}

export interface VerificationInfo {
  status: VerificationStatus;
  id?: string;
  submittedAt?: string;
  verifiedOn?: string;
  institution?: string;
  documentType?: string;
  rejectionReason?: string;
  code?: string;
  documents?: VerificationDocument[];
  guardianConsent?: boolean;
  guardianContact?: string;
  expiresAt?: string | null;
}

export type VerificationKind = 'citizen' | 'volunteer_adult' | 'volunteer_student';

export interface VerificationApplication {
  id: string;
  userId?: string;
  applicantName: string;
  applicantPhone: string;
  applicantEmail?: string;
  applicantAge?: number | null;
  applicantIsMinor?: boolean;
  kind: VerificationKind;
  status: 'pending' | 'approved' | 'rejected' | 'resubmission_requested' | 'revoked' | 'expired';
  submittedAt: string;
  institution: string;
  documentType: string;
  documents: VerificationDocument[];
  note?: string;
  decisionNote?: string;
  volunteerCode?: string;
  guardianConsent?: boolean;
  guardianContact?: string;
  selfRole?: 'citizen' | 'volunteer';
}

export interface LedgerEntry {
  id: string;
  at: string;
  title: string;
  detail?: string;
  points: number;
  kind: 'task' | 'bonus' | 'redemption' | 'adjustment' | 'reversal';
  ref?: string;
}

export interface BadgeDef {
  id: string;
  code: string;
  title: string;
  description: string;
  icon: string;
  earned: boolean;
  earnedAt?: string;
}

export interface CertificateDef {
  id: string;
  code: string;
  title: string;
  subtitle?: string;
  description: string;
  pointsCost: number;
  minTasks: number;
  active: boolean;
}

export interface IssuedCertificate {
  id: string;
  certificateNo: string;
  title: string;
  rewardCode?: string;
  subtitle?: string;
  recipientName?: string;
  issuedAt: string;
  pointsSpent: number;
  status: 'valid' | 'revoked';
}

export interface Qualification {
  id: string;
  title: string;
  issuer: string;
  type?: string;
  status: 'pending' | 'approved' | 'rejected' | 'expired' | 'revoked';
  submittedAt: string;
  note?: string;
}

export interface VolunteerProfile {
  id: string;
  name: string;
  initials: string;
  phone: string;
  email: string;
  area: string;
  city: string;
  accountType: 'adult' | 'student';
  volunteerCode: string;
  rating: number;
  ratingCount: number;
  tasksCompleted: number;
  points: number;
  lifetimeEarned: number;
  serviceRadiusKm: number;
  skills: string[];
  available: boolean;
  sosOptIn: boolean;
  sosEligible: boolean;
  leaderboardOptIn: boolean;
  bio: string;
  languages: string[];
  /** Preferred language code on the account (en, hi, ...). */
  language?: string;
  joinedAt: string;
  qualifications: Qualification[];
  verified: boolean;
  isMinor?: boolean;
  guardianConsent?: boolean;
  dateOfBirth?: string | null;
  activeTasks?: number;
  hasLocation?: boolean;
  preferredCategories?: string[];
  institutionId?: string | null;
  pendingQualificationsCount?: number;
}

export interface CitizenProfile {
  id: string;
  name: string;
  initials: string;
  phone: string;
  email: string;
  area: string;
  city: string;
  state?: string;
  dateOfBirth?: string | null;
  language: string;
  joinedAt: string;
  largerText: boolean;
}

export interface CitizenVerification extends VerificationInfo {}
export interface VolunteerVerification extends VerificationInfo {}

export type SafetyCategory =
  | 'harassment'
  | 'safety_concern'
  | 'fraud'
  | 'inappropriate_behaviour'
  | 'privacy'
  | 'other';

export interface SafetyReport {
  id: string;
  reporterId?: string;
  reporterName: string;
  reporterRole: 'citizen' | 'volunteer';
  reportedAccountId?: string | null;
  reportedName: string;
  category: SafetyCategory | string;
  description: string;
  severity?: string;
  requestId?: string;
  requestTitle?: string;
  status: 'open' | 'under_review' | 'resolved' | 'dismissed';
  createdAt: string;
  resolutionNote?: string;
  self?: boolean;
}

export interface Dispute {
  id: string;
  requestId: string;
  requestTitle: string;
  assignmentId?: string | null;
  raisedById?: string;
  raisedBy: string;
  raisedByRole: 'citizen' | 'volunteer';
  against: string;
  reason: string;
  status: 'open' | 'under_review' | 'resolved';
  createdAt: string;
  resolutionNote?: string;
  outcome?: 'complete_task' | 'cancel_task' | 'reopen';
}

export interface AdminUser {
  id: string;
  name: string;
  email: string;
  phone: string;
  role: 'citizen' | 'volunteer' | 'admin' | 'institution_reviewer';
  status: 'active' | 'suspended' | 'pending_deletion' | 'deleted';
  joinedAt: string;
  area: string;
  verified: boolean;
  accountType?: 'student' | 'adult';
  tasks?: number;
  points?: number;
  verificationCode?: string;
  suspendReason?: string;
  suspendedUntil?: string | null;
  lastSeenAt?: string | null;
  deletionScheduledFor?: string | null;
  preferredLanguage?: string;
}

export interface AdminAction {
  id: string;
  at: string;
  actor: string;
  action: string;
  entityType?: string;
  entity: string;
  detail: string;
}

export interface AdminMetrics {
  totalCitizens: number;
  totalVolunteers: number;
  approvedVolunteers: number;
  pendingVerifications: number;
  openRequests: number;
  activeAssignments: number;
  completedTasks: number;
  sosEventsTotal: number;
  sosEventsActive: number;
  safetyReportsOpen: number;
  disputesOpen: number;
  pendingQualifications: number;
  pointsAwardedTotal: number;
  generatedAt: string;
}

export interface MatchingCandidate {
  volunteerId: string;
  displayName: string;
  volunteerCode?: string | null;
  distanceKm: number;
  score: number;
  breakdown: Record<string, number>;
  activeTasks: number;
  completedTasks: number;
  avgRating?: number | null;
  ratingCount: number;
}

/** View of platform settings built from GET /admin/settings (plus the award rule used for display). */
export interface PlatformSettings {
  defaultMatchingRadiusKm: number;
  maxMatchingRadiusKm: number;
  sosRadiusKm: number;
  requestExpiryHours: number;
  bonusFiveStars: number;
  bonusFourStars: number;
  maxProofPhotos: number;
  outboxMaxAttempts: number;
  supportEmail: string;
  taskProofRequired: boolean;
  sosAckTimeoutSeconds: number;
  officialEmergencyNumber: string;
  pointsBase: number;
  pointsDifficultyMedium: number;
  pointsDifficultyHigh: number;
  pointsTaskCap: number;
  broadcastLimit: number;
  maxActiveTasksPerVolunteer: number;
  leaderboardMinTasks: number;
  /** Raw backend settings, keyed by backend key. */
  raw: Record<string, unknown>;
}

/** Raw settings as returned by GET /admin/settings. */
export interface SettingItem {
  key: string;
  value: unknown;
  defaultValue: unknown;
  type: string;
  description: string;
  isOverride: boolean;
}

export interface AdminProfile {
  name: string;
  initials: string;
  role: string;
  email?: string;
}

export interface LeaderboardEntry {
  rank: number;
  displayName: string;
  points: number;
  completedTasks: number;
  volunteerCode?: string | null;
}

export type Result<T = undefined> = {
  ok: true;
  data?: T;
} | {
  ok: false;
  error: string;
  code?: string;
}
