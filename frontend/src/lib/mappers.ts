import {
  getCategory,
  qualificationLabel,
  skillLabel,
  sosCategoryLabel,
} from '../data/catalog';
import type {
  AdminAction,
  AdminMetrics,
  AdminProfile,
  AdminUser,
  AiSuggestion,
  AppNotification,
  BadgeDef,
  CategoryId,
  CertificateDef,
  CitizenProfile,
  Dispute,
  HelpRequest,
  IssuedCertificate,
  LedgerEntry,
  MatchingCandidate,
  Offer,
  OfferStatus,
  PlatformSettings,
  Priority,
  Proof,
  Qualification,
  RequestEvent,
  RequestStatus,
  SafetyReport,
  SettingItem,
  SosAlert,
  SosCategory,
  SosRecipient,
  SosStatus,
  TrustedContact,
  Urgency,
  VerificationApplication,
  VerificationDocument,
  VerificationInfo,
  VerificationStatus,
  VolunteerProfile,
} from '../types';
import type {
  AccountAdminRead,
  AdminActionRead,
  ApproxLocationRead,
  ExactLocationRead,
  AdminVerificationRead,
  ClassificationRead,
  DisputeRead,
  DocumentRead,
  FeedbackRead,
  MeResponse,
  NearbyRequestDetailRead,
  NearbyRequestRead,
  NotificationRead,
  OfferForCitizenRead,
  BackendOfferStatus,
  Page,
  PointsSummaryRead,
  PointTransactionRead,
  ProofRead,
  QualificationRead,
  RequestEventRead,
  RequestRead,
  RewardItemRead,
  SafetyReportRead,
  SettingRead,
  SosRead,
  SosRecipientAdminRead,
  SosVolunteerAlertRead,
  TaskRead,
  TrustedContactRead,
  VerificationRead,
  VerificationSummaryRead,
  VolunteerProfileRead,
  VolunteerPublicRead,
  CertificateRead,
  DashboardMetricsRead,
  BackendRequestStatus,
  BackendAssignmentStatus,
  BackendSosStatus,
  BackendVerificationStatus,
} from './backend-types';
import { classificationToSuggestion } from './ai';

export const PAGE_SIZE = 100;

// ── Small helpers ───────────────────────────────────────────────────────

const AVATAR_COLORS = ['#0F766E', '#B45309', '#7C3AED', '#BE123C', '#1D4ED8', '#15803D', '#C2410C', '#9D174D', '#0E7490', '#4338CA'];

export function initialsOf(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '·';
  const first = parts[0][0] ?? '';
  const last = parts.length > 1 ? parts[parts.length - 1][0] ?? '' : '';
  return (first + last).toUpperCase();
}

export function firstNameOf(name: string): string {
  return name.trim().split(/\s+/)[0] || 'Neighbour';
}

export function colorFor(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  return AVATAR_COLORS[Math.abs(hash) % AVATAR_COLORS.length];
}

export function humanize(value: string | null | undefined): string {
  if (!value) return '—';
  const s = value.replace(/_/g, ' ').trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function round1(n: number): number {
  return Math.round(n * 10) / 10;
}

/** True when the API included the exact (private) location for an authorised viewer. */
export function exactLocationOf(loc: ApproxLocationRead | ExactLocationRead | null | undefined): ExactLocationRead | null {
  if (loc && typeof (loc as ExactLocationRead).latitude === 'number' && typeof (loc as ExactLocationRead).longitude === 'number') {
    return loc as ExactLocationRead;
  }
  return null;
}

// ── Enum / status mapping ───────────────────────────────────────────────

export function mapRequestStatus(status: BackendRequestStatus): RequestStatus {
  switch (status) {
    case 'open':
      return 'open';
    case 'offers_received':
      return 'offers';
    case 'volunteer_confirmed':
      return 'assigned';
    case 'in_progress':
      return 'in_progress';
    case 'awaiting_completion_confirmation':
      return 'awaiting_confirmation';
    case 'completed':
      return 'completed';
    case 'canceled':
      return 'cancelled';
    case 'expired':
      return 'expired';
    case 'disputed':
      return 'disputed';
    case 'draft':
    default:
      return 'open';
  }
}

export function mapAssignmentStatus(status: BackendAssignmentStatus): RequestStatus {
  switch (status) {
    case 'assigned':
      return 'assigned';
    case 'in_progress':
      return 'in_progress';
    case 'awaiting_confirmation':
      return 'awaiting_confirmation';
    case 'completed':
      return 'completed';
    case 'canceled':
      return 'cancelled';
    case 'disputed':
      return 'disputed';
    default:
      return 'assigned';
  }
}

export function mapOfferStatus(status: BackendOfferStatus): OfferStatus {
  switch (status) {
    case 'pending':
      return 'pending';
    case 'selected':
      return 'selected';
    case 'rejected':
      return 'declined';
    case 'withdrawn':
      return 'withdrawn';
    case 'expired':
      return 'expired';
    default:
      return 'pending';
  }
}

export function mapSosStatus(status: BackendSosStatus): SosStatus {
  return status;
}

export function mapVerificationStatus(status: BackendVerificationStatus | null | undefined): VerificationStatus {
  return status ?? 'not_started';
}

export function mapCategorySlug(category: { slug?: string | null; is_emergency?: boolean } | null | undefined): CategoryId {
  const slug = category?.slug;
  if (slug === 'medical_emergency' || category?.is_emergency) return 'medical_emergency';
  return (slug as CategoryId) || 'other';
}

// ── AI classification ───────────────────────────────────────────────────

export function mapAi(c: ClassificationRead | null | undefined): AiSuggestion | undefined {
  if (!c) return undefined;
  return classificationToSuggestion(c);
}

// ── Volunteer / citizen public shapes ───────────────────────────────────

export function mapPublicVolunteer(v: VolunteerPublicRead) {
  return {
    id: v.account_id,
    name: v.first_name,
    firstName: v.first_name,
    initials: initialsOf(v.first_name),
    color: colorFor(v.account_id),
    rating: v.avg_rating ?? 0,
    ratingCount: v.rating_count,
    tasksCompleted: v.completed_tasks_count,
    skills: (v.skills ?? []).map(skillLabel),
    verifiedQualifications: (v.verified_qualifications ?? []).map(qualificationLabel),
    code: v.volunteer_code ?? '',
    accountType: (v.volunteer_type === 'student' ? 'student' : 'adult') as 'adult' | 'student',
    isMinor: v.is_minor,
  };
}

export function mapOffer(o: OfferForCitizenRead): Offer {
  const v = o.volunteer;
  const name = v?.first_name || 'Volunteer';
  return {
    id: o.id,
    requestId: o.request_id,
    volunteerId: o.volunteer_id,
    volunteerName: name,
    initials: initialsOf(name),
    color: colorFor(o.volunteer_id),
    rating: v?.avg_rating ?? 0,
    ratingCount: v?.rating_count ?? 0,
    tasksCompleted: v?.completed_tasks_count ?? 0,
    skills: (v?.skills ?? []).map(skillLabel),
    verifiedQualifications: (v?.verified_qualifications ?? []).map((q) => qualificationLabel(q)),
    message: o.message ?? undefined,
    status: mapOfferStatus(o.status),
    createdAt: o.created_at,
    volunteerCode: v?.volunteer_code ?? undefined,
    accountType: v?.volunteer_type === 'student' ? 'student' : 'adult',
    isMinor: v?.is_minor,
  };
}

// ── Requests / events / proofs ──────────────────────────────────────────

interface EventMeta {
  label: string;
  actor: RequestEvent['actor'];
}

const EVENT_META: Record<string, EventMeta> = {
  'request.created': { label: 'Request created', actor: 'citizen' },
  'request.updated': { label: 'Request updated', actor: 'citizen' },
  'request.submitted': { label: 'Request posted', actor: 'citizen' },
  'request.broadcast': { label: 'Shared with nearby volunteers', actor: 'system' },
  'request.canceled': { label: 'Request cancelled', actor: 'citizen' },
  'request.expired': { label: 'Request expired', actor: 'system' },
  'request.completed': { label: 'Request completed', actor: 'system' },
  'offer.created': { label: 'Volunteer offered help', actor: 'volunteer' },
  'offer.withdrawn': { label: 'Offer withdrawn', actor: 'volunteer' },
  'offer.selected': { label: 'Volunteer confirmed', actor: 'citizen' },
  'offer.rejected': { label: 'Offer closed', actor: 'system' },
  'offer.expired': { label: 'Offer expired', actor: 'system' },
  'assignment.created': { label: 'Volunteer assigned', actor: 'system' },
  'assignment.started': { label: 'Volunteer started the task', actor: 'volunteer' },
  'assignment.proof_uploaded': { label: 'Photo proof uploaded', actor: 'volunteer' },
  'assignment.finished': { label: 'Marked finished — awaiting confirmation', actor: 'volunteer' },
  'assignment.completed': { label: 'Completion confirmed', actor: 'citizen' },
  'assignment.canceled': { label: 'Task cancelled', actor: 'system' },
  'assignment.disputed': { label: 'Issue raised for review', actor: 'system' },
  'feedback.submitted': { label: 'Feedback submitted', actor: 'citizen' },
  'dispute.created': { label: 'Dispute opened', actor: 'citizen' },
  'dispute.resolved': { label: 'Dispute resolved by support', actor: 'admin' },
};

export function eventMeta(eventType: string, payload: Record<string, unknown> = {}): { label: string; detail?: string; actor: RequestEvent['actor'] } {
  const meta = EVENT_META[eventType];
  let detail: string | undefined;
  if (eventType === 'request.broadcast' && typeof payload.volunteers_notified === 'number') {
    detail = `${payload.volunteers_notified} nearby volunteer${payload.volunteers_notified === 1 ? '' : 's'} notified`;
  } else if (eventType === 'dispute.resolved' && typeof payload.outcome === 'string') {
    detail = `Outcome: ${humanize(payload.outcome)}`;
  }
  return {
    label: meta?.label ?? humanize(eventType.split('.').slice(-1)[0]) ?? eventType,
    detail,
    actor: meta?.actor ?? 'system',
  };
}

export function mapEvent(e: RequestEventRead): RequestEvent {
  const meta = eventMeta(e.event_type, e.payload ?? {});
  return { id: e.id, at: e.created_at, label: meta.label, detail: meta.detail, actor: meta.actor };
}

export function mapProof(p: ProofRead): Proof {
  return {
    id: p.id,
    fileName: `proof-${p.id.slice(0, 8)}`,
    contentType: p.content_type,
    url: p.url ?? null,
    addedAt: p.created_at,
    caption: p.caption ?? null,
    scanStatus: p.scan_status,
  };
}

export interface MapRequestOptions {
  citizenName?: string;
  citizenPhone?: string;
  citizenShort?: string;
  volunteer?: VolunteerPublicRead | null;
  assignmentId?: string | null;
  hasExactAddress?: boolean;
}

export function mapRequest(r: RequestRead, source: HelpRequest['source'], opts: MapRequestOptions = {}): HelpRequest {
  const loc = r.location ?? null;
  const exact = exactLocationOf(loc);
  const isExact = Boolean(exact);
  const category = mapCategorySlug(r.category);
  const def = getCategory(category);
  const ai = mapAi(r.ai_classification);
  const citizenName = opts.citizenName ?? '';
  const vol = opts.volunteer !== undefined ? opts.volunteer : r.active_volunteer ?? null;
  const area = r.public_area_label || loc?.area_label || loc?.city || 'Area not shared';
  const addressParts = exact ? [exact.address_line, exact.landmark].filter(Boolean) : [];
  return {
    id: r.id,
    title: r.title,
    description: r.description,
    category,
    subcategory: r.subcategory ?? null,
    priority: r.priority_tier as Priority,
    urgency: r.urgency as Urgency,
    status: mapRequestStatus(r.status),
    createdAt: r.created_at,
    scheduledFor: r.scheduled_for ?? null,
    whenNeeded: r.when_needed,
    area,
    exactAddress: addressParts.join(' · '),
    lat: exact ? exact.latitude : loc ? loc.public_latitude : 28.59,
    lng: exact ? exact.longitude : loc ? loc.public_longitude : 77.22,
    citizenId: r.citizen_id,
    citizenName: citizenName || 'Citizen',
    citizenShort: opts.citizenShort ?? (citizenName ? firstNameOf(citizenName) : 'your neighbour'),
    citizenPhone: opts.citizenPhone,
    ai,
    volunteerId: r.active_volunteer?.account_id ?? undefined,
    volunteer: vol ? mapPublicVolunteer(vol) : undefined,
    taskId: opts.assignmentId ?? r.active_assignment_id ?? undefined,
    pointsValue: def.basePoints,
    proofs: [],
    timeline: [],
    source,
    offerCount: r.offer_count,
    expiresAt: r.expires_at ?? null,
    additionalInstructions: r.additional_instructions ?? null,
    requiredSkills: r.category?.required_skills ?? [],
    requiredQualifications: r.category?.requires_qualifications ?? [],
    emergencyGuidance: r.emergency_guidance ?? null,
    hasExactAddress: opts.hasExactAddress ?? isExact,
    completedAt: r.completed_at ?? undefined,
    cancelledReason: r.cancel_reason ?? undefined,
  };
}

/** Maps a nearby-feed item (volunteer view: approximate area + distance only). */
export function mapNearbyRequest(n: NearbyRequestRead | NearbyRequestDetailRead, source: HelpRequest['source'] = 'feed'): HelpRequest {
  const loc = n.approx_location ?? null;
  const category = mapCategorySlug(n.category);
  const def = getCategory(category);
  const myOffer = 'my_offer' in n ? n.my_offer : null;
  const detail = 'eligibility' in n ? n : null;
  let status: RequestStatus = 'open';
  if (n.my_offer_status === 'pending') status = 'offers';
  else if (n.my_offer_status === 'selected') status = 'assigned';
  else if (n.my_offer_status === 'rejected' || n.my_offer_status === 'withdrawn' || n.my_offer_status === 'expired') status = 'assigned';
  // If the viewer's offer was declined/withdrawn, the request may still be open for others.
  if (n.my_offer_status === 'rejected' || n.my_offer_status === 'withdrawn') status = 'open';
  return {
    id: n.id,
    title: n.title,
    description: n.description,
    category,
    subcategory: n.subcategory ?? null,
    priority: n.priority_tier as Priority,
    urgency: n.urgency as Urgency,
    status,
    createdAt: n.posted_at ?? new Date().toISOString(),
    scheduledFor: n.scheduled_for ?? null,
    whenNeeded: n.when_needed,
    area: loc?.area_label || loc?.city || 'Nearby area',
    exactAddress: '',
    lat: loc?.public_latitude ?? 28.59,
    lng: loc?.public_longitude ?? 77.22,
    distanceKm: round1(n.distance_km),
    citizenId: '',
    citizenName: 'A neighbour',
    citizenShort: 'your neighbour',
    volunteerId: myOffer?.status === 'selected' ? 'self' : undefined,
    pointsValue: def.basePoints,
    proofs: [],
    timeline: [],
    source,
    expiresAt: n.expires_at ?? null,
    requiredSkills: n.required_skills ?? [],
    requiredQualifications: n.required_qualifications ?? [],
    eligibility: detail ? { eligible: detail.eligibility.eligible, reasons: detail.eligibility.reasons ?? [] } : undefined,
    myOfferStatus: n.my_offer_status ? mapOfferStatus(n.my_offer_status) : null,
    hasExactAddress: false,
  };
}

/** Maps a volunteer task (assignment) into the unified HelpRequest view shape. */
export function mapTask(t: TaskRead, myVolunteerId?: string): HelpRequest {
  const r = t.request;
  const loc = r?.location ?? null;
  const exact = exactLocationOf(loc);
  const category = mapCategorySlug(r?.category);
  const def = getCategory(category);
  const base = r ? mapRequest(r, 'task', { hasExactAddress: Boolean(exact) }) : null;
  const requesterName = t.requester?.full_name ?? '';
  const proofs = (t.proofs ?? []).map(mapProof);
  const fb: FeedbackRead | null = t.feedback ?? null;
  const timeline: RequestEvent[] = ([
    { id: `${t.id}-created`, at: r?.created_at ?? t.assigned_at, label: 'Request posted', actor: 'citizen' },
    { id: `${t.id}-assigned`, at: t.assigned_at, label: 'Volunteer confirmed', actor: 'citizen' },
    ...(t.started_at ? [{ id: `${t.id}-started`, at: t.started_at, label: 'Task started', actor: 'volunteer' as const }] : []),
    ...(t.finished_at ? [{ id: `${t.id}-finished`, at: t.finished_at, label: 'Marked finished — awaiting confirmation', actor: 'volunteer' as const }] : []),
    ...(t.completed_at ? [{ id: `${t.id}-completed`, at: t.completed_at, label: 'Completion confirmed', actor: 'citizen' as const }] : []),
    ...(t.canceled_at ? [{ id: `${t.id}-canceled`, at: t.canceled_at, label: 'Task cancelled', detail: t.cancel_reason ?? undefined, actor: 'system' as const }] : []),
  ] as RequestEvent[]).sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime());
  return {
    ...(base ?? {
      id: t.request_id,
      title: 'Help request',
      description: '',
      category,
      priority: 'low' as Priority,
      urgency: 'normal' as Urgency,
      whenNeeded: 'immediate' as const,
      area: 'Your area',
      exactAddress: '',
      lat: 28.59,
      lng: 77.22,
      citizenId: '',
      citizenName: requesterName || 'Citizen',
      citizenShort: t.requester?.first_name || 'Citizen',
        pointsValue: def.basePoints,
      offerCount: 0,
    }),
    id: t.request_id,
    taskId: t.id,
    status: mapAssignmentStatus(t.status),
    source: 'task',
    createdAt: r?.created_at ?? t.assigned_at,
    area: r?.public_area_label || loc?.area_label || 'Your area',
    exactAddress: exact ? [exact.address_line, exact.landmark].filter(Boolean).join(' · ') : '',
    lat: exact?.latitude ?? loc?.public_latitude ?? 28.59,
    lng: exact?.longitude ?? loc?.public_longitude ?? 77.22,
    hasExactAddress: Boolean(exact),
    citizenId: r?.citizen_id ?? '',
    citizenName: requesterName || 'Citizen',
    citizenShort: t.requester?.first_name || 'Citizen',
    volunteerId: t.volunteer?.account_id ?? myVolunteerId,
    volunteer: t.volunteer ? mapPublicVolunteer(t.volunteer) : undefined,
    proofs,
    rating: fb?.rating,
    feedback: fb?.comment ?? undefined,
    safetyFlag: fb?.safety_issue_flag ?? undefined,
    feedbackSubmitted: Boolean(fb),
    completedAt: t.completed_at ?? undefined,
    cancelledReason: t.cancel_reason ?? undefined,
    durationMinutes: t.duration_minutes ?? null,
    startedAt: t.started_at ?? null,
    finishedAt: t.finished_at ?? null,
    timeline,
    pointsValue: base?.pointsValue ?? def.basePoints,
  };
}

// ── SOS ─────────────────────────────────────────────────────────────────

export function mapSosRecipient(r: SosRecipientAdminRead): SosRecipient {
  const name = r.volunteer_name || 'Volunteer';
  return {
    recipientId: r.recipient_id,
    volunteerId: r.volunteer_id,
    name,
    initials: initialsOf(name),
    volunteerCode: r.volunteer_code ?? null,
    distanceKm: typeof r.distance_m === 'number' ? round1(r.distance_m / 1000) : null,
    status: r.status,
  };
}

export function mapSos(s: SosRead, opts: { areaFallback?: string } = {}): SosAlert {
  const exact = exactLocationOf(s.location ?? null);
  const area = s.approx_location?.area_label || opts.areaFallback || s.approx_location?.city || 'Approx. area shared';
  const address = s.address_text || exact?.address_line || undefined;
  const recipients = (s.recipients ?? []).map(mapSosRecipient);
  return {
    id: s.id,
    citizenId: s.citizen_id,
    citizenName: 'Citizen',
    citizenPhone: null,
    category: s.category as SosCategory,
    description: s.description ?? '',
    area,
    exactAddress: address ?? '',
    lat: exact?.latitude ?? s.approx_location?.public_latitude ?? 28.59,
    lng: exact?.longitude ?? s.approx_location?.public_longitude ?? 77.22,
    createdAt: s.created_at,
    status: mapSosStatus(s.status),
    acknowledgedBy: s.acknowledged_by_id ?? undefined,
    acknowledgedAt: s.acknowledged_at ?? undefined,
    resolvedAt: s.resolved_at ?? undefined,
    canceledAt: s.canceled_at ?? undefined,
    escalatedAt: s.escalated_at ?? undefined,
    authoritiesNotified: s.authorities_notified,
    authoritiesNote: s.authorities_note ?? undefined,
    authoritiesAt: s.authorities_notified_at ?? undefined,
    recipients,
    officialEmergencyNumber: s.official_emergency_number || '112',
    alertsQueued: s.alerts_queued,
  };
}

export function mapSosAlertForVolunteer(a: SosVolunteerAlertRead, myVolunteerId?: string): SosAlert {
  const exact = a.exact_location ?? null;
  const area = a.approx_location?.area_label || a.approx_location?.city || 'Approx. area shared';
  const loc = exact ?? a.approx_location;
  const status: SosStatus = a.status === 'acknowledged' ? 'acknowledged' : a.status === 'expired' ? 'expired' : 'alerting';
  return {
    id: a.sos_event_id,
    recipientId: a.recipient_id,
    recipientStatus: a.status,
    citizenId: '',
    citizenName: a.citizen_name ?? '',
    citizenPhone: null,
    category: a.category as SosCategory,
    description: a.description ?? '',
    area,
    exactAddress: exact ? [exact.address_line, exact.landmark].filter(Boolean).join(' · ') : '',
    authoritiesNotified: false,
    lat: exact ? exact.latitude : a.approx_location?.public_latitude ?? 28.59,
    lng: exact ? exact.longitude : a.approx_location?.public_longitude ?? 77.22,
    createdAt: a.created_at,
    status,
    acknowledgedAt: a.acknowledged_at ?? undefined,
    recipients: [
      {
        recipientId: a.recipient_id,
        volunteerId: myVolunteerId ?? 'self',
        name: 'You',
        initials: 'YOU',
        volunteerCode: null,
        distanceKm: typeof a.distance_m === 'number' ? round1(a.distance_m / 1000) : null,
        status: a.status,
      },
    ],
    officialEmergencyNumber: a.official_emergency_number || '112',
  };
}

export function mapSosToastMessage(a: SosAlert): string {
  return `${sosCategoryLabel(a.category)} emergency`;
}

// ── Notifications ───────────────────────────────────────────────────────

function notificationKind(type: string): AppNotification['kind'] {
  if (type.startsWith('sos.')) return 'sos';
  if (type.startsWith('task.')) return 'task';
  if (type.startsWith('offer.') || type === 'request.new_offer' || type === 'request.volunteer_selected' || type === 'request.new_match') return 'offer';
  if (type.startsWith('points.') || type.startsWith('badge.') || type.startsWith('reward.')) return 'points';
  if (type.startsWith('verification.')) return 'verification';
  if (type.includes('safety') || type.includes('dispute')) return 'safety';
  return 'system';
}

/** Builds a best-effort in-app deep link from the notification payload. */
export function notificationLink(n: NotificationRead, audience: AppNotification['audience']): string | undefined {
  const d = n.data ?? {};
  const str = (key: string) => (typeof d[key] === 'string' ? (d[key] as string) : undefined);
  const requestId = str('request_id');
  if (audience === 'citizen') {
    if (n.type === 'request.new_offer' && requestId) return `/citizen/requests/${requestId}/offers`;
    if (n.type.startsWith('sos.')) return '/citizen/sos';
    if (n.type.startsWith('verification.')) return '/citizen/verification';
    if (n.type.startsWith('task.') || n.type.startsWith('request.')) return '/citizen/home';
  } else if (audience === 'volunteer') {
    if (n.type === 'task.assigned' && requestId) return '/volunteer/tasks';
    if (n.type === 'sos.alert') return '/volunteer/home';
    if (n.type === 'request.new_match' && requestId) return `/volunteer/requests/${requestId}`;
    if (n.type.startsWith('verification.')) return '/volunteer/verification';
    if (n.type.startsWith('points.') || n.type.startsWith('badge.')) return '/volunteer/points';
  } else {
    if (n.type === 'admin.verification_pending') return '/admin/verifications';
    if (n.type.startsWith('admin.sos_')) return '/admin/sos';
    if (n.type === 'admin.safety_report') return '/admin/reports';
    if (n.type === 'admin.dispute_opened') return '/admin/reports';
    if (n.type === 'admin.qualification_pending') return '/admin/verifications';
  }
  return undefined;
}

export function mapNotification(n: NotificationRead, audience: AppNotification['audience']): AppNotification {
  return {
    id: n.id,
    audience,
    kind: notificationKind(n.type),
    type: n.type,
    title: n.title,
    body: n.body,
    at: n.created_at,
    read: Boolean(n.read_at),
    link: notificationLink(n, audience),
  };
}

// ── Trusted contacts, verification, qualifications ──────────────────────

export function mapTrustedContact(c: TrustedContactRead): TrustedContact {
  return {
    id: c.id,
    name: c.name,
    relation: c.relationship_label ?? '',
    phone: c.phone,
    notifyOnSos: c.notify_on_sos,
  };
}

export function mapDocument(d: DocumentRead): VerificationDocument {
  return {
    id: d.id,
    documentType: d.document_type,
    fileName: d.original_filename ?? null,
    contentType: d.content_type,
    sizeBytes: d.size_bytes,
    scanStatus: d.scan_status,
    uploadedAt: d.uploaded_at ?? d.created_at,
  };
}

export function mapVerification(
  v: VerificationRead | VerificationSummaryRead | null | undefined,
  extra: { code?: string; institution?: string; guardianContact?: string | null } = {},
): VerificationInfo {
  if (!v) return { status: 'not_started', code: extra.code, institution: extra.institution };
  const full = v as VerificationRead;
  return {
    status: mapVerificationStatus(v.status),
    id: v.id,
    submittedAt: v.submitted_at ?? undefined,
    verifiedOn: v.reviewed_at ?? undefined,
    institution: extra.institution,
    documentType: full.document_type ?? undefined,
    rejectionReason: v.decision_reason ?? undefined,
    expiresAt: v.expires_at ?? null,
    documents: Array.isArray(full.documents) ? full.documents.map(mapDocument) : undefined,
    guardianConsent: full.guardian_consent,
    guardianContact: full.guardian_contact ?? extra.guardianContact ?? undefined,
    code: extra.code,
  };
}

export function mapAdminVerification(v: AdminVerificationRead): VerificationApplication {
  const kind: VerificationApplication['kind'] =
    v.role === 'citizen' ? 'citizen' : v.volunteer_type === 'student' ? 'volunteer_student' : 'volunteer_adult';
  const status = (v.status === 'draft' ? 'pending' : v.status) as VerificationApplication['status'];
  return {
    id: v.id,
    userId: v.account_id,
    applicantName: v.applicant_name ?? 'Applicant',
    applicantPhone: v.applicant_phone ?? '',
    applicantEmail: v.applicant_email ?? undefined,
    applicantAge: v.applicant_age ?? null,
    applicantIsMinor: v.applicant_is_minor ?? undefined,
    kind,
    status,
    submittedAt: v.submitted_at ?? v.created_at,
    institution: v.institution_name ?? (v.role === 'volunteer' ? 'Not provided' : '—'),
    documentType: v.document_type ?? v.documents?.[0]?.document_type ?? '—',
    documents: (v.documents ?? []).map(mapDocument),
    decisionNote: v.decision_reason ?? undefined,
    guardianConsent: v.guardian_consent,
    guardianContact: v.guardian_contact ?? undefined,
  };
}

export function mapQualification(q: QualificationRead): Qualification {
  return {
    id: q.id,
    title: q.title,
    issuer: q.issuing_body ?? '—',
    type: q.qualification_type,
    status: q.status,
    submittedAt: q.created_at,
    note: q.review_note ?? undefined,
  };
}

export function mapLedger(t: PointTransactionRead): LedgerEntry {
  const kind: LedgerEntry['kind'] =
    t.txn_type === 'award' ? 'task' : t.txn_type === 'feedback_bonus' ? 'bonus' : t.txn_type;
  return {
    id: t.id,
    at: t.created_at,
    title: t.reason,
    detail: t.reference,
    points: t.points,
    kind,
    ref: t.reference,
  };
}

export function mapBadge(entry: PointsSummaryRead['badges'][number]): BadgeDef {
  return {
    id: entry.badge.id,
    code: entry.badge.code,
    title: entry.badge.name,
    description: entry.badge.description,
    icon: entry.badge.icon ?? '',
    earned: true,
    earnedAt: entry.awarded_at,
  };
}

// ── Rewards / certificates ──────────────────────────────────────────────

export function mapReward(r: RewardItemRead): CertificateDef {
  return {
    id: r.id,
    code: r.code,
    title: r.title,
    subtitle: r.description,
    description: r.description,
    pointsCost: r.points_cost,
    minTasks: r.requires_min_tasks,
    active: r.is_active,
  };
}

export function mapCertificate(c: CertificateRead): IssuedCertificate {
  return {
    id: c.id,
    certificateNo: c.certificate_no,
    title: c.title,
    rewardCode: c.reward_item.code,
    subtitle: c.reward_item.description,
    issuedAt: c.issued_at,
    pointsSpent: c.points_spent,
    status: c.status === 'issued' ? 'valid' : 'revoked',
  };
}

// ── Profiles ────────────────────────────────────────────────────────────

export function mapCitizenProfile(me: MeResponse): CitizenProfile {
  const a = me.account;
  const p = me.citizen_profile;
  return {
    id: a.id,
    name: a.full_name,
    initials: initialsOf(a.full_name),
    phone: a.phone ?? '',
    email: a.email ?? '',
    area: p?.locality ?? '',
    city: p?.city ?? '',
    state: p?.state ?? undefined,
    dateOfBirth: p?.date_of_birth ?? null,
    language: a.preferred_language,
    joinedAt: a.created_at,
    largerText: false,
  };
}

export interface VolunteerExtras {
  points?: PointsSummaryRead | null;
  qualifications?: QualificationRead[] | null;
  institutionName?: string | null;
}

export function mapVolunteerProfile(me: MeResponse, extras: VolunteerExtras = {}): VolunteerProfile {
  const a = me.account;
  const p: VolunteerProfileRead | null | undefined = me.volunteer_profile;
  const qualifies = (extras.qualifications ?? []).map(mapQualification);
  if (!p) {
    return {
      id: a.id,
      name: a.full_name,
      initials: initialsOf(a.full_name),
      phone: a.phone ?? '',
      email: a.email ?? '',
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
      languages: [a.preferred_language],
      joinedAt: a.created_at,
      qualifications: qualifies,
      verified: false,
    };
  }
  return {
    id: a.id,
    name: a.full_name,
    initials: initialsOf(a.full_name),
    phone: a.phone ?? '',
    email: a.email ?? '',
    area: p.city ?? '',
    city: p.city ?? '',
    accountType: p.volunteer_type === 'student' ? 'student' : 'adult',
    volunteerCode: p.volunteer_code ?? '',
    rating: p.avg_rating ?? 0,
    ratingCount: p.rating_count,
    tasksCompleted: p.completed_tasks_count,
    points: extras.points?.balance ?? p.points_balance,
    lifetimeEarned: extras.points?.lifetime_earned ?? p.points_balance,
    serviceRadiusKm: p.service_radius_km,
    skills: (p.skills ?? []).map((s) => s.code),
    available: p.is_available,
    sosOptIn: p.sos_opt_in,
    sosEligible: p.sos_eligible,
    leaderboardOptIn: p.leaderboard_opt_in,
    bio: '',
    languages: p.languages ?? [],
    language: a.preferred_language,
    joinedAt: a.created_at,
    qualifications: qualifies,
    verified: p.verified,
    isMinor: p.is_minor,
    guardianConsent: p.guardian_consent,
    dateOfBirth: p.date_of_birth ?? null,
    activeTasks: p.active_tasks_count,
    hasLocation: p.has_location,
    preferredCategories: p.preferred_category_slugs ?? [],
    institutionId: p.institution_id ?? null,
    pendingQualificationsCount: p.pending_qualifications_count,
  };
}

// ── Admin ───────────────────────────────────────────────────────────────

export function mapAdminUser(a: AccountAdminRead): AdminUser {
  return {
    id: a.id,
    name: a.full_name,
    email: a.email ?? '',
    phone: a.phone ?? '',
    role: a.role,
    status: a.status,
    joinedAt: a.created_at,
    area: '',
    verified: false,
    suspendReason: a.suspended_reason ?? undefined,
    suspendedUntil: a.suspended_until ?? null,
    lastSeenAt: a.last_seen_at ?? null,
    deletionScheduledFor: a.deletion_scheduled_for ?? null,
    preferredLanguage: a.preferred_language,
  };
}

export function mapAdminAction(a: AdminActionRead, actorName?: string): AdminAction {
  return {
    id: a.id,
    at: a.created_at,
    actor: actorName || (a.admin_id ? `Admin ${a.admin_id.slice(0, 8)}` : 'System'),
    action: a.action,
    entityType: a.entity_type,
    entity: a.entity_id ?? '',
    detail: a.reason,
  };
}

export function mapMetrics(m: DashboardMetricsRead): AdminMetrics {
  return {
    totalCitizens: m.total_citizens,
    totalVolunteers: m.total_volunteers,
    approvedVolunteers: m.approved_volunteers,
    pendingVerifications: m.pending_verifications,
    openRequests: m.open_requests,
    activeAssignments: m.active_assignments,
    completedTasks: m.completed_tasks,
    sosEventsTotal: m.sos_events_total,
    sosEventsActive: m.sos_events_active,
    safetyReportsOpen: m.safety_reports_open,
    disputesOpen: m.disputes_open,
    pendingQualifications: m.pending_qualifications,
    pointsAwardedTotal: m.points_awarded_total,
    generatedAt: m.generated_at,
  };
}

export interface ReportExtras {
  reporterName?: string;
  reporterRole?: 'citizen' | 'volunteer';
  reportedName?: string;
  requestTitle?: string;
  self?: boolean;
}

export function mapSafetyReport(r: SafetyReportRead, extras: ReportExtras = {}): SafetyReport {
  return {
    id: r.id,
    reporterId: r.reporter_id,
    reporterName: extras.reporterName,
    reporterRole: extras.reporterRole,
    reportedAccountId: r.reported_account_id ?? null,
    reportedName: extras.reportedName,
    category: r.category,
    description: r.description,
    severity: r.severity,
    requestId: r.request_id ?? undefined,
    requestTitle: extras.requestTitle,
    status: r.status,
    createdAt: r.created_at,
    resolutionNote: r.resolution_note ?? undefined,
    self: extras.self,
  } as SafetyReport;
}

export interface DisputeExtras {
  requestTitle?: string;
  raisedBy?: string;
  raisedByRole?: 'citizen' | 'volunteer';
  against?: string;
}

export function mapDispute(d: DisputeRead, extras: DisputeExtras = {}): Dispute {
  return {
    id: d.id,
    requestId: d.request_id,
    requestTitle: extras.requestTitle,
    assignmentId: d.assignment_id ?? null,
    raisedById: d.raised_by_id,
    raisedBy: extras.raisedBy,
    raisedByRole: extras.raisedByRole,
    against: extras.against,
    reason: d.reason,
    status: d.status,
    createdAt: d.created_at,
    resolutionNote: d.resolution_note ?? undefined,
    outcome: d.outcome ?? undefined,
  } as Dispute;
}

// ── Settings / matching / leaderboard ───────────────────────────────────

export function mapSettings(list: SettingRead[]): PlatformSettings {
  const raw: Record<string, unknown> = {};
  for (const s of list) raw[s.key] = s.value;
  const num = (key: string, fallback: number): number => {
    const v = raw[key];
    const n = typeof v === 'number' ? v : Number(v);
    return Number.isFinite(n) ? n : fallback;
  };
  const bool = (key: string, fallback: boolean): boolean => {
    const v = raw[key];
    if (typeof v === 'boolean') return v;
    if (v === 'true') return true;
    if (v === 'false') return false;
    return fallback;
  };
  const str = (key: string, fallback: string): string => {
    const v = raw[key];
    return typeof v === 'string' && v ? v : fallback;
  };
  return {
    defaultMatchingRadiusKm: num('matching_radius_km', 10),
    maxMatchingRadiusKm: num('max_matching_radius_km', 50),
    sosRadiusKm: num('sos_radius_km', 5),
    requestExpiryHours: num('request_expiry_hours', 72),
    bonusFiveStars: num('points_feedback_bonus_5', 5),
    bonusFourStars: num('points_feedback_bonus_4', 2),
    maxProofPhotos: num('max_proof_photos', 3),
    outboxMaxAttempts: num('outbox_max_attempts', 5),
    supportEmail: str('support_email', 'support@helpx.org'),
    taskProofRequired: bool('task_proof_required', true),
    sosAckTimeoutSeconds: num('sos_ack_timeout_seconds', 120),
    officialEmergencyNumber: str('default_official_emergency_number', '112'),
    pointsBase: num('points_base', 10),
    pointsDifficultyMedium: num('points_difficulty_medium', 5),
    pointsDifficultyHigh: num('points_difficulty_high', 10),
    pointsTaskCap: num('points_task_cap', 40),
    broadcastLimit: num('request_broadcast_limit', 20),
    maxActiveTasksPerVolunteer: num('max_active_tasks_per_volunteer', 3),
    leaderboardMinTasks: num('leaderboard_min_tasks', 0),
    raw,
  };
}

export function mapSettingItems(list: SettingRead[]): SettingItem[] {
  return list.map((s) => ({
    key: s.key,
    value: s.value,
    defaultValue: s.default,
    type: s.type,
    description: s.description,
    isOverride: s.is_override,
  }));
}

export function mapCandidate(c: {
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
}): MatchingCandidate {
  return {
    volunteerId: c.volunteer_id,
    displayName: c.display_name,
    volunteerCode: c.volunteer_code ?? null,
    distanceKm: round1(c.distance_km),
    score: c.score,
    breakdown: c.breakdown,
    activeTasks: c.active_tasks,
    completedTasks: c.completed_tasks,
    avgRating: c.avg_rating ?? null,
    ratingCount: c.rating_count,
  };
}

export function adminProfileFromMe(me: MeResponse): AdminProfile {
  return {
    name: me.account.full_name,
    initials: initialsOf(me.account.full_name),
    role: me.account.role === 'admin' ? 'Administrator' : me.account.role.replace(/_/g, ' '),
    email: me.account.email ?? undefined,
  };
}

/** Reads all items from a paginated endpoint (backend caps page_size; loop safely). */
export async function fetchAllPages<T>(
  fetchPage: (page: number, pageSize: number) => Promise<Page<T>>,
  pageSize = 100,
  maxPages = 20,
): Promise<T[]> {
  const out: T[] = [];
  for (let page = 1; page <= maxPages; page += 1) {
    const res = await fetchPage(page, pageSize);
    out.push(...(res.items ?? []));
    if (!res.items || res.items.length < pageSize || out.length >= (res.total ?? 0)) break;
  }
  return out;
}

// Re-export a few backend types used directly by the store.
export type {
  AccountAdminRead,
  AdminVerificationRead,
  DisputeRead,
  MeResponse,
  Page,
  PointsSummaryRead,
  RequestRead,
  SafetyReportRead,
  SettingRead,
  SosRead,
  TaskRead,
  VerificationRead,
  VolunteerPublicRead,
};
