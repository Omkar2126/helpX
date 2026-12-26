/** DTOs mirroring the FastAPI backend responses (see /openapi.json). Fields are snake_case. */

export type AccountRole = 'citizen' | 'volunteer' | 'admin' | 'institution_reviewer';
export type BackendAccountStatus = 'active' | 'suspended' | 'pending_deletion' | 'deleted';
export type BackendVerificationStatus =
  | 'draft'
  | 'pending'
  | 'resubmission_requested'
  | 'approved'
  | 'rejected'
  | 'revoked'
  | 'expired';
export type BackendRequestStatus =
  | 'draft'
  | 'open'
  | 'offers_received'
  | 'volunteer_confirmed'
  | 'in_progress'
  | 'awaiting_completion_confirmation'
  | 'completed'
  | 'canceled'
  | 'expired'
  | 'disputed';
export type BackendOfferStatus = 'pending' | 'selected' | 'rejected' | 'withdrawn' | 'expired';
export type BackendAssignmentStatus =
  | 'assigned'
  | 'in_progress'
  | 'awaiting_confirmation'
  | 'completed'
  | 'canceled'
  | 'disputed';
export type BackendSosStatus = 'alerting' | 'acknowledged' | 'escalated' | 'resolved' | 'canceled' | 'expired';
export type BackendUrgency = 'low' | 'normal' | 'high' | 'critical';
export type BackendPriorityTier = 'low' | 'medium' | 'high';
export type ScanStatus = 'pending' | 'clean' | 'infected' | 'failed' | 'unscanned';

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  refresh_expires_in: number;
}

export interface AccountRead {
  id: string;
  role: AccountRole;
  full_name: string;
  phone?: string | null;
  email?: string | null;
  preferred_language: string;
  status: BackendAccountStatus;
  created_at: string;
  last_seen_at?: string | null;
}

export interface CitizenProfileRead {
  date_of_birth?: string | null;
  locality?: string | null;
  city?: string | null;
  state?: string | null;
}

export interface VerificationSummaryRead {
  id: string;
  status: BackendVerificationStatus;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  decision_reason?: string | null;
  expires_at?: string | null;
}

export interface PermissionsRead {
  is_verified: boolean;
  can_create_request: boolean;
  can_offer_help: boolean;
  can_receive_sos_alerts: boolean;
}

export interface MeResponse {
  account: AccountRead;
  verification?: VerificationSummaryRead | null;
  citizen_profile?: CitizenProfileRead | null;
  volunteer_profile?: VolunteerProfileRead | null;
  permissions: PermissionsRead;
  notification_preferences: Record<string, boolean>;
}

export interface AuthSessionResponse extends MeResponse {
  tokens: TokenPair;
}

export interface NotificationPreferences {
  [key: string]: boolean;
}

export interface SkillRead {
  id: string;
  code: string;
  name: string;
  description?: string | null;
  requires_qualification: boolean;
  qualification_type?: string | null;
  is_active: boolean;
}

export interface InstitutionRead {
  id: string;
  name: string;
  institution_type: string;
  city?: string | null;
  state?: string | null;
  is_active: boolean;
}

export interface CategoryRead {
  id: string;
  slug: string;
  name: string;
  description: string;
  icon?: string | null;
  priority_tier: BackendPriorityTier;
  risk_level: 'low' | 'medium' | 'high';
  is_emergency: boolean;
  subcategories: string[];
  required_skills: string[];
  requires_qualifications: string[];
  min_volunteer_age: number;
  allow_minor: boolean;
  points_difficulty: number;
  is_active: boolean;
  sort_order: number;
}

export interface ClassificationRead {
  id: string;
  request_id?: string | null;
  provider: string;
  model: string;
  fallback_used: boolean;
  suggested_category_slug?: string | null;
  category?: CategoryRead | null;
  subcategory?: string | null;
  priority_tier?: BackendPriorityTier | null;
  urgency?: BackendUrgency | null;
  required_skills: string[];
  risk_indicators: string[];
  professional_assistance_recommended: boolean;
  clarification_required: boolean;
  clarification_question?: string | null;
  explanation: string;
  confidence: number;
  created_at: string;
}

export interface ApproxLocationRead {
  public_latitude: number;
  public_longitude: number;
  area_label?: string | null;
  city?: string | null;
  state?: string | null;
}

export interface ExactLocationRead extends ApproxLocationRead {
  latitude: number;
  longitude: number;
  address_line?: string | null;
  landmark?: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface NotificationRead {
  id: string;
  type: string;
  title: string;
  body: string;
  data: Record<string, unknown>;
  created_at: string;
  read_at?: string | null;
}

export interface NotificationListResponse extends Page<NotificationRead> {
  unread: number;
}

export interface VolunteerPublicRead {
  account_id: string;
  first_name: string;
  volunteer_code?: string | null;
  volunteer_type?: string | null;
  is_minor: boolean;
  completed_tasks_count: number;
  avg_rating?: number | null;
  rating_count: number;
  verified_qualifications: string[];
  skills: string[];
}

export interface RequesterDetailsRead {
  full_name: string;
  age?: number | null;
  first_name: string;
}

export interface ProofRead {
  id: string;
  content_type: string;
  size_bytes: number;
  caption?: string | null;
  scan_status: ScanStatus;
  created_at: string;
  url?: string | null;
}

export interface FeedbackRead {
  id: string;
  assignment_id: string;
  request_id: string;
  citizen_id: string;
  rating: number;
  comment?: string | null;
  safety_issue_flag: boolean;
  created_at: string;
}

export interface RequestRead {
  id: string;
  citizen_id: string;
  title: string;
  description: string;
  category?: CategoryRead | null;
  subcategory?: string | null;
  priority_tier: BackendPriorityTier;
  urgency: BackendUrgency;
  status: BackendRequestStatus;
  when_needed: 'immediate' | 'scheduled';
  scheduled_for?: string | null;
  additional_instructions?: string | null;
  public_area_label?: string | null;
  expires_at?: string | null;
  submitted_at?: string | null;
  completed_at?: string | null;
  canceled_at?: string | null;
  cancel_reason?: string | null;
  created_at: string;
  updated_at: string;
  offer_count: number;
  location?: ApproxLocationRead | ExactLocationRead | null;
  ai_classification?: ClassificationRead | null;
  emergency_guidance?: string | null;
  /** Preview only. */
  active_assignment_id?: string | null;
  active_volunteer?: VolunteerPublicRead | null;
}

export interface RequestEventRead {
  id: string;
  request_id: string;
  actor_id?: string | null;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface OfferRead {
  id: string;
  request_id: string;
  volunteer_id: string;
  message?: string | null;
  status: BackendOfferStatus;
  created_at: string;
  responded_at?: string | null;
}

export interface OfferForCitizenRead extends OfferRead {
  volunteer?: VolunteerPublicRead | null;
}

export interface OfferForVolunteerRead extends OfferRead {
  request?: RequestRead | null;
}

export interface DisputeRead {
  id: string;
  request_id: string;
  assignment_id?: string | null;
  raised_by_id: string;
  reason: string;
  status: 'open' | 'under_review' | 'resolved';
  outcome?: 'complete_task' | 'cancel_task' | 'reopen' | null;
  resolution_note?: string | null;
  resolved_by_id?: string | null;
  resolved_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface EligibilityRead {
  eligible: boolean;
  reasons: string[];
  requirements: Record<string, unknown>;
}

export interface NearbyRequestRead {
  id: string;
  title: string;
  description: string;
  category?: CategoryRead | null;
  subcategory?: string | null;
  priority_tier: BackendPriorityTier;
  urgency: BackendUrgency;
  when_needed: 'immediate' | 'scheduled';
  scheduled_for?: string | null;
  approx_location?: ApproxLocationRead | null;
  distance_km: number;
  required_skills: string[];
  required_qualifications: string[];
  posted_at?: string | null;
  expires_at?: string | null;
  my_offer_status?: BackendOfferStatus | null;
}

export interface NearbyRequestDetailRead extends NearbyRequestRead {
  eligibility: EligibilityRead;
  my_offer?: OfferRead | null;
}

export interface TaskRead {
  id: string;
  request_id: string;
  status: BackendAssignmentStatus;
  assigned_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  completed_at?: string | null;
  canceled_at?: string | null;
  cancel_reason?: string | null;
  duration_minutes?: number | null;
  request?: RequestRead | null;
  volunteer?: VolunteerPublicRead | null;
  requester?: RequesterDetailsRead | null;
  proofs: ProofRead[];
  feedback?: FeedbackRead | null;
  review?: Record<string, unknown> | null;
}

export interface ProofUploadTicket {
  proof_id: string;
  upload_url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface PointsSummaryRead {
  balance: number;
  lifetime_earned: number;
  completed_tasks: number;
  active_tasks: number;
  badges: { badge: BadgeRead; awarded_at: string }[];
  certificates_count: number;
  recent_transactions: PointTransactionRead[];
}

export interface BadgeRead {
  id: string;
  code: string;
  name: string;
  description: string;
  icon?: string | null;
  criteria: Record<string, unknown>;
}

export interface PointTransactionRead {
  id: string;
  assignment_id?: string | null;
  txn_type: 'award' | 'feedback_bonus' | 'adjustment' | 'redemption' | 'reversal';
  points: number;
  reason: string;
  reference: string;
  created_at: string;
}

export interface RewardItemRead {
  id: string;
  code: string;
  title: string;
  description: string;
  points_cost: number;
  requires_min_tasks: number;
  is_active: boolean;
  sort_order: number;
}

export interface CertificateRead {
  id: string;
  certificate_no: string;
  title: string;
  points_spent: number;
  status: 'issued' | 'revoked';
  issued_at: string;
  reward_item: RewardItemRead;
}

export interface CertificateVerifyRead {
  certificate_no: string;
  valid: boolean;
  title?: string | null;
  recipient_display_name?: string | null;
  issued_at?: string | null;
  status?: 'issued' | 'revoked' | null;
  message: string;
}

export interface LeaderboardRead {
  entries: { rank: number; display_name: string; points: number; completed_tasks: number; volunteer_code?: string | null }[];
  note: string;
}

export interface QualificationRead {
  id: string;
  volunteer_id: string;
  qualification_type: string;
  title: string;
  issuing_body?: string | null;
  status: 'pending' | 'approved' | 'rejected' | 'expired' | 'revoked';
  expires_at?: string | null;
  reviewed_at?: string | null;
  review_note?: string | null;
  created_at: string;
}

export interface TrustedContactRead {
  id: string;
  name: string;
  phone: string;
  relationship_label?: string | null;
  notify_on_sos: boolean;
  created_at: string;
}

export interface SafetyReportRead {
  id: string;
  reporter_id: string;
  reported_account_id?: string | null;
  request_id?: string | null;
  assignment_id?: string | null;
  category: 'harassment' | 'safety_concern' | 'fraud' | 'inappropriate_behaviour' | 'privacy' | 'other';
  description: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  status: 'open' | 'under_review' | 'resolved' | 'dismissed';
  resolution_note?: string | null;
  resolved_by_id?: string | null;
  resolved_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SosRecipientAdminRead {
  recipient_id: string;
  volunteer_id: string;
  volunteer_name?: string | null;
  volunteer_code?: string | null;
  distance_m?: number | null;
  status: 'queued' | 'sent' | 'failed' | 'invalid_token' | 'acknowledged' | 'expired';
  attempts: number;
  last_error?: string | null;
  sent_at?: string | null;
  acknowledged_at?: string | null;
}

export interface SosRead {
  id: string;
  citizen_id: string;
  category: 'medical' | 'personal_safety' | 'fire' | 'accident' | 'other';
  description?: string | null;
  status: BackendSosStatus;
  consent_given: boolean;
  approx_location: ApproxLocationRead;
  location?: ExactLocationRead | null;
  address_text?: string | null;
  official_emergency_number: string;
  official_call_recommended: boolean;
  authorities_notified: boolean;
  authorities_notified_at?: string | null;
  authorities_note?: string | null;
  escalation_due_at?: string | null;
  escalated_at?: string | null;
  acknowledged_by_id?: string | null;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  canceled_at?: string | null;
  expires_at?: string | null;
  created_at: string;
  updated_at: string;
  alerts_queued: number;
  recipients?: SosRecipientAdminRead[] | null;
}

export interface SosVolunteerAlertRead {
  recipient_id: string;
  sos_event_id: string;
  category: 'medical' | 'personal_safety' | 'fire' | 'accident' | 'other';
  description?: string | null;
  status: 'queued' | 'sent' | 'failed' | 'invalid_token' | 'acknowledged' | 'expired';
  distance_m?: number | null;
  approx_location: ApproxLocationRead;
  exact_location?: ExactLocationRead | null;
  citizen_name?: string | null;
  citizen_age?: number | null;
  official_emergency_number: string;
  official_call_recommended: boolean;
  created_at: string;
  acknowledged_at?: string | null;
  sent_at?: string | null;
}

export interface DocumentRead {
  id: string;
  document_type: string;
  original_filename?: string | null;
  content_type: string;
  size_bytes: number;
  scan_status: ScanStatus;
  scan_details?: string | null;
  uploaded_at?: string | null;
  created_at: string;
}

export interface DocumentUploadTicket {
  document_id: string;
  upload_url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface VerificationRead {
  id: string;
  account_id: string;
  role: AccountRole;
  volunteer_type?: 'adult' | 'student' | null;
  document_type?: string | null;
  institution_id?: string | null;
  guardian_consent: boolean;
  guardian_contact?: string | null;
  status: BackendVerificationStatus;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  reviewed_by_id?: string | null;
  decision_reason?: string | null;
  expires_at?: string | null;
  created_at: string;
  updated_at: string;
  documents: DocumentRead[];
}

export interface AdminVerificationRead extends VerificationRead {
  applicant_name?: string | null;
  applicant_phone?: string | null;
  applicant_email?: string | null;
  institution_name?: string | null;
  applicant_age?: number | null;
  applicant_is_minor?: boolean | null;
}

export interface VolunteerProfileRead {
  account_id: string;
  full_name: string;
  volunteer_type: 'adult' | 'student';
  volunteer_code?: string | null;
  date_of_birth?: string | null;
  age?: number | null;
  is_minor: boolean;
  institution_id?: string | null;
  guardian_consent: boolean;
  verified: boolean;
  is_available: boolean;
  service_radius_km: number;
  city?: string | null;
  languages: string[];
  completed_tasks_count: number;
  sos_opt_in: boolean;
  sos_eligible: boolean;
  leaderboard_opt_in: boolean;
  preferred_category_slugs: string[];
  skills: SkillRead[];
  approved_qualifications: string[];
  pending_qualifications_count: number;
  has_location: boolean;
  location_updated_at?: string | null;
  avg_rating?: number | null;
  rating_count: number;
  points_balance: number;
  active_tasks_count: number;
}

export interface DashboardMetricsRead {
  total_citizens: number;
  total_volunteers: number;
  approved_volunteers: number;
  pending_verifications: number;
  open_requests: number;
  active_assignments: number;
  completed_tasks: number;
  sos_events_total: number;
  sos_events_active: number;
  safety_reports_open: number;
  disputes_open: number;
  pending_qualifications: number;
  points_awarded_total: number;
  generated_at: string;
}

export interface AccountAdminRead {
  id: string;
  role: AccountRole;
  full_name: string;
  phone?: string | null;
  email?: string | null;
  status: BackendAccountStatus;
  preferred_language: string;
  suspended_reason?: string | null;
  suspended_at?: string | null;
  suspended_until?: string | null;
  institution_id?: string | null;
  created_at: string;
  last_seen_at?: string | null;
  deletion_requested_at?: string | null;
  deletion_scheduled_for?: string | null;
}

export interface SettingRead {
  key: string;
  value: unknown;
  default: unknown;
  type: string;
  description: string;
  is_override: boolean;
}

export interface AdminActionRead {
  id: string;
  admin_id?: string | null;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  reason: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface MatchingCandidateRead {
  volunteer_id: string;
  display_name: string;
  volunteer_code?: string | null;
  distance_km: number;
  score: number;
  breakdown: Record<string, number>;
  active_tasks: number;
  completed_tasks: number;
  avg_rating?: number | null;
  rating_count: number;
}

export interface MatchingPreviewRead {
  request_id: string;
  category_slug?: string | null;
  subcategory?: string | null;
  radius_km: number;
  candidates: MatchingCandidateRead[];
  total_candidates: number;
}

export interface MessageResponse {
  message: string;
  code?: string | null;
}

export interface AccountDeletionStatus {
  status: BackendAccountStatus;
  deletion_requested_at?: string | null;
  deletion_scheduled_for?: string | null;
  message: string;
}

export interface SosAcknowledgeResponse {
  recipient_id: string;
  status: string;
  acknowledged_at: string;
  sos_event_id: string;
  sos_status: BackendSosStatus;
  message: string;
}
