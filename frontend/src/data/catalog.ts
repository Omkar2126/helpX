import type {
  AreaDef,
  CategoryDef,
  CategoryId,
  Priority,
  SkillDef,
  SosCategory,
} from '../types';

/**
 * Static catalogue mirrored from the backend taxonomy (GET /api/v1/categories,
 * /categories/skills). The backend remains the source of truth; this copy lets the
 * UI render labels and icons before the first network response.
 */

export const CATEGORIES: CategoryDef[] = [
  {
    id: 'elderly_assistance',
    label: 'Elderly assistance',
    short: 'Elderly care',
    description: 'Friendly support for seniors: companionship, mobility and medicine reminders.',
    minPriority: 'low',
    basePoints: 10,
    skills: ['Elderly assistance', 'Companionship'],
    tone: 'amber',
    requiredSkills: ['elderly_support'],
    requiredQualifications: [],
  },
  {
    id: 'daily_assistance',
    label: 'Daily assistance',
    short: 'Daily help',
    description: 'Everyday help with household chores, meal preparation and small tasks.',
    minPriority: 'low',
    basePoints: 10,
    skills: ['Household tasks'],
    tone: 'orange',
    requiredSkills: ['household_chores'],
    requiredQualifications: [],
  },
  {
    id: 'grocery_household',
    label: 'Grocery & household errands',
    short: 'Groceries',
    description: 'Groceries, bill payments and essential errands.',
    minPriority: 'low',
    basePoints: 10,
    skills: ['Grocery & errand shopping'],
    tone: 'emerald',
    requiredSkills: ['grocery_shopping'],
    requiredQualifications: [],
  },
  {
    id: 'accessibility_assistance',
    label: 'Accessibility assistance',
    short: 'Accessibility',
    description: 'Support for people with visual, hearing or mobility disabilities.',
    minPriority: 'low',
    basePoints: 10,
    skills: ['Accessibility assistance'],
    tone: 'sky',
    requiredSkills: ['accessibility_support'],
    requiredQualifications: [],
  },
  {
    id: 'navigation_travel',
    label: 'Navigation & travel guidance',
    short: 'Navigation',
    description: 'Directions and guidance for commuting or reaching a destination.',
    minPriority: 'low',
    basePoints: 10,
    skills: ['Navigation & travel guidance'],
    tone: 'lime',
    requiredSkills: ['navigation_support'],
    requiredQualifications: [],
  },
  {
    id: 'digital_literacy',
    label: 'Digital literacy',
    short: 'Digital help',
    description: 'Help using smartphones, online forms and staying safe from scams.',
    minPriority: 'medium',
    basePoints: 15,
    skills: ['Digital literacy'],
    tone: 'violet',
    requiredSkills: ['digital_literacy'],
    requiredQualifications: [],
  },
  {
    id: 'educational_support',
    label: 'Educational support',
    short: 'Education',
    description: 'Tutoring, exam preparation and career guidance for students.',
    minPriority: 'medium',
    basePoints: 15,
    skills: ['Educational tutoring'],
    tone: 'teal',
    requiredSkills: ['tutoring'],
    requiredQualifications: [],
  },
  {
    id: 'safe_accompaniment',
    label: 'Safe accompaniment',
    short: 'Accompaniment',
    description: 'Accompanying citizens during walks, commutes or appointments. Adults only.',
    minPriority: 'medium',
    basePoints: 15,
    skills: ['Companionship & safe accompaniment'],
    tone: 'rose',
    requiredSkills: ['companionship'],
    requiredQualifications: [],
  },
  {
    id: 'specialized_services',
    label: 'Specialized services',
    short: 'Specialized',
    description: 'Regulated tasks that need verified qualifications (electrical, childcare, medical care).',
    minPriority: 'medium',
    basePoints: 20,
    skills: ['Electrical safety work', 'Childcare', 'Medical care'],
    tone: 'sky',
    requiredSkills: [],
    requiredQualifications: [],
  },
  {
    id: 'other',
    label: 'Other',
    short: 'Other',
    description: 'Something that does not fit another category — describe it in your own words.',
    minPriority: 'low',
    basePoints: 10,
    skills: [],
    tone: 'teal',
    requiredSkills: [],
    requiredQualifications: [],
  },
];

export const EMERGENCY_CATEGORY: CategoryDef = {
  id: 'medical_emergency',
  label: 'Medical emergency',
  short: 'Emergency',
  description: 'Emergency medical help goes straight to 112 and SOS — never to volunteer matching.',
  minPriority: 'high',
  basePoints: 0,
  skills: ['First aid', 'CPR', 'Medical care'],
  tone: 'rose',
  emergency: true,
  requiredSkills: [],
  requiredQualifications: [],
};

export const REQUEST_CATEGORIES = CATEGORIES;

export function getCategory(id: CategoryId | string): CategoryDef {
  if (id === 'medical_emergency') return EMERGENCY_CATEGORY;
  return CATEGORIES.find((c) => c.id === id) ?? CATEGORIES[CATEGORIES.length - 1];
}

export const PRIORITY_META: Record<
  Priority,
  { label: string; hint: string; tone: 'low' | 'medium' | 'high'; order: number }
> = {
  low: { label: 'Low', hint: 'Can wait a little — flexible timing.', tone: 'low', order: 0 },
  medium: { label: 'Medium', hint: 'Needs attention today.', tone: 'medium', order: 1 },
  high: { label: 'High', hint: 'Urgent, same-day help.', tone: 'high', order: 2 },
};

export const PRIORITY_ORDER: Record<Priority, number> = { low: 0, medium: 1, high: 2 };

export const AREAS: AreaDef[] = [
  { name: 'Lodhi Colony', lat: 28.5893, lng: 77.2198 },
  { name: 'Jor Bagh', lat: 28.5862, lng: 77.2115 },
  { name: 'Khan Market', lat: 28.6004, lng: 77.227 },
  { name: 'Sundar Nagar', lat: 28.5952, lng: 77.2352 },
  { name: 'Golf Links', lat: 28.5919, lng: 77.2337 },
  { name: 'Nizamuddin West', lat: 28.588, lng: 77.244 },
  { name: 'Defence Colony', lat: 28.5729, lng: 77.231 },
  { name: 'Lajpat Nagar', lat: 28.5677, lng: 77.2433 },
];

export const MAP_BOUNDS = { minLat: 28.56, maxLat: 28.612, minLng: 77.19, maxLng: 77.252 };

export const SOS_CATEGORIES: { id: SosCategory; label: string; hint: string }[] = [
  { id: 'medical', label: 'Medical', hint: 'Injury or sudden illness' },
  { id: 'fire', label: 'Fire or hazard', hint: 'Smoke, gas leak, live wire' },
  { id: 'personal_safety', label: 'Personal safety', hint: 'Threat, followed or unsafe' },
  { id: 'accident', label: 'Accident', hint: 'Road accident or fall' },
  { id: 'other', label: 'Other', hint: 'Something else urgent' },
];

export function sosCategoryLabel(id: SosCategory | string): string {
  return SOS_CATEGORIES.find((c) => c.id === id)?.label ?? 'Emergency';
}

/** Skills as returned by GET /api/v1/categories/skills. */
export const SKILL_CATALOG: SkillDef[] = [
  { code: 'accessibility_support', name: 'Accessibility assistance', requiresQualification: false },
  { code: 'household_chores', name: 'Basic household tasks', requiresQualification: false },
  { code: 'cpr', name: 'CPR', requiresQualification: true, qualificationType: 'cpr' },
  { code: 'childcare', name: 'Childcare', requiresQualification: true, qualificationType: 'childcare' },
  { code: 'companionship', name: 'Companionship & safe accompaniment', requiresQualification: false },
  { code: 'digital_literacy', name: 'Digital literacy', requiresQualification: false },
  { code: 'tutoring', name: 'Educational tutoring', requiresQualification: false },
  { code: 'elderly_support', name: 'Elderly assistance', requiresQualification: false },
  { code: 'electrical_safety', name: 'Electrical safety work', requiresQualification: true, qualificationType: 'electrical_safety' },
  { code: 'first_aid', name: 'First aid', requiresQualification: true, qualificationType: 'first_aid' },
  { code: 'grocery_shopping', name: 'Grocery & errand shopping', requiresQualification: false },
  { code: 'language_support', name: 'Language assistance', requiresQualification: false },
  { code: 'medical_care', name: 'Medical care', requiresQualification: true, qualificationType: 'medical_professional' },
  { code: 'navigation_support', name: 'Navigation & travel guidance', requiresQualification: false },
];

export const SKILL_LABELS: Record<string, string> = Object.fromEntries(
  SKILL_CATALOG.map((s) => [s.code, s.name]),
);

export function skillLabel(code: string): string {
  return SKILL_LABELS[code] ?? code.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export const QUALIFICATION_TYPES: { code: string; label: string; hint: string }[] = [
  { code: 'first_aid', label: 'First aid', hint: 'First-aid training certificate' },
  { code: 'cpr', label: 'CPR', hint: 'Cardiopulmonary resuscitation training' },
  { code: 'childcare', label: 'Childcare', hint: 'Childcare or early-years qualification' },
  { code: 'electrical_safety', label: 'Electrical safety', hint: 'Electrical safety / wireman certificate' },
  { code: 'medical_professional', label: 'Medical professional', hint: 'Nursing / medical registration' },
];

export function qualificationLabel(code: string): string {
  return QUALIFICATION_TYPES.find((q) => q.code === code)?.label ?? code.replace(/_/g, ' ');
}

/** Qualification type required by a skill code (if any). */
export function qualificationForSkill(skillCode: string): string | null {
  return SKILL_CATALOG.find((s) => s.code === skillCode)?.qualificationType ?? null;
}

/** Skill codes required for a category (union across the static catalogue). */
export function requiredSkillsFor(category: CategoryId): string[] {
  return getCategory(category).requiredSkills ?? [];
}

export const LANGUAGES: { code: string; label: string }[] = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'हिन्दी (Hindi)' },
  { code: 'pa', label: 'ਪੰਜਾਬੀ (Punjabi)' },
  { code: 'ur', label: 'اردو (Urdu)' },
  { code: 'bn', label: 'বাংলা (Bengali)' },
  { code: 'ta', label: 'தமிழ் (Tamil)' },
  { code: 'mr', label: 'मराठी (Marathi)' },
];

export function languageLabel(code: string): string {
  return LANGUAGES.find((l) => l.code === code)?.label ?? code;
}

export const SAFETY_CATEGORIES: { value: string; label: string }[] = [
  { value: 'safety_concern', label: 'Safety concern' },
  { value: 'harassment', label: 'Harassment' },
  { value: 'fraud', label: 'Fraud or money request' },
  { value: 'inappropriate_behaviour', label: 'Inappropriate behaviour' },
  { value: 'privacy', label: 'Privacy concern' },
  { value: 'other', label: 'Something else' },
];

export function safetyCategoryLabel(value: string): string {
  return SAFETY_CATEGORIES.find((c) => c.value === value)?.label ?? value.replace(/_/g, ' ');
}

export const SAMPLE_FEEDBACK = {
  five: 'Arrived on time, kind and patient. Made a stressful evening much easier.',
  four: 'Quick and helpful — thank you!',
};

/** Demo-safe area lookup: snap any coordinate to the nearest known area label. */
export function nearestArea(lat: number, lng: number): string {
  let best = AREAS[0];
  let bestD = Number.POSITIVE_INFINITY;
  for (const a of AREAS) {
    const d = (a.lat - lat) ** 2 + (a.lng - lng) ** 2;
    if (d < bestD) {
      bestD = d;
      best = a;
    }
  }
  return best.name;
}
