import { CATEGORIES, EMERGENCY_CATEGORY, getCategory, PRIORITY_ORDER, skillLabel } from '../data/catalog';
import type { AiSuggestion, CategoryId, Priority, SosCategory, Urgency } from '../types';
import type { ClassificationRead } from './backend-types';
import { apiFetch } from './api';

/**
 * Request classification.
 *
 * 1. A local emergency pre-check always runs first, so emergency wording can never be
 *    downgraded to ordinary matching — it routes straight to SOS / Call 112.
 * 2. Otherwise the backend classifier (POST /api/v1/ai/classify) is asked. It is advisory:
 *    the citizen confirms or changes category, priority and timing before posting.
 * 3. If the backend classifier is unavailable, the local keyword rules below fill in.
 */

const MEDICAL_EMERGENCY = [
  /\bchest pain\b/i, /\bheart attack\b/i, /\bcan'?t breathe\b/i, /\bcannot breathe\b/i, /\bnot breathing\b/i,
  /\bunconscious\b/i, /\bpassed out\b/i, /\bsevere bleeding\b/i, /\bbleeding heavily\b/i, /\bstroke\b/i,
  /\bseizure\b/i, /\boverdose\b/i, /\bpoisoning\b/i, /\bchoking\b/i, /\bsuicid(?:e|al)\b/i, /\bself[- ]harm\b/i,
  /\bslurred speech\b/i, /\bface drooping\b/i, /\bbreathless\b/i, /\bno pulse\b/i,
];

const FIRE_OR_ELECTRICAL = [
  /\bon fire\b/i, /\bhouse fire\b/i, /\bkitchen fire\b/i, /\bheavy smoke\b/i, /\bgas leak\b/i,
  /\bsmell(?:s|ing)? (?:of )?gas\b/i, /\blpg leak\b/i, /\blive wire\b/i, /\belectric shock\b/i,
  /\bsparking\b/i, /\bshort circuit\b/i, /\bwiring (?:is )?burning\b/i,
];

const UNSAFE = [
  /\bbeing followed\b/i, /\bfollowing me\b/i, /\bfollowed me\b/i, /\bthreatened me\b/i, /\bphysically attacked\b/i,
  /\bsomeone broke in\b/i, /\bbreak[- ]in\b/i, /\bscared for my safety\b/i, /\bin danger\b/i, /\bunsafe right now\b/i,
];

/** Words that must always escalate to SOS no matter which category was picked. */
export function emergencyCheck(text: string): { sosCategory: SosCategory; risk: string } | null {
  if (MEDICAL_EMERGENCY.some((p) => p.test(text))) return { sosCategory: 'medical', risk: 'Possible medical emergency' };
  if (FIRE_OR_ELECTRICAL.some((p) => p.test(text))) return { sosCategory: 'fire', risk: 'Fire or electrical hazard' };
  if (UNSAFE.some((p) => p.test(text))) return { sosCategory: 'personal_safety', risk: 'Immediate personal safety risk' };
  return null;
}

const CATEGORY_KEYWORDS: Partial<Record<CategoryId, { words: string[]; strong?: string[] }>> = {
  elderly_assistance: {
    words: ['elderly', 'grandma', 'grandmother', 'grandpa', 'grandfather', 'senior', 'old age', 'medicine', 'medicines', 'prescription', 'tablet', 'pension', 'companionship', 'lonely', 'dadi', 'nani'],
    strong: ['elderly', 'medicine', 'prescription', 'grandmother', 'grandfather'],
  },
  daily_assistance: {
    words: ['cook', 'cooking', 'meal', 'clean', 'cleaning', 'laundry', 'pet', 'dog', 'chores', 'wash', 'dishes', 'tidy', 'household'],
    strong: ['meal', 'cooking', 'cleaning', 'laundry', 'chores'],
  },
  grocery_household: {
    words: ['grocery', 'groceries', 'vegetables', 'milk', 'bread', 'carry bags', 'shopping', 'market', 'errand', 'queue', 'kirana', 'supermarket', 'bill', 'water bill', 'electricity bill'],
    strong: ['grocery', 'groceries', 'carry bags', 'supermarket', 'bill'],
  },
  accessibility_assistance: {
    words: ['wheelchair', 'ramp', 'blind', 'visually impaired', 'hearing', 'sign language', 'disability', 'crutches', 'walker', 'accessibility', 'special needs', 'braille', 'read aloud'],
    strong: ['wheelchair', 'ramp', 'visually impaired', 'accessibility', 'sign language'],
  },
  digital_literacy: {
    words: ['phone', 'whatsapp', 'video call', 'zoom', 'laptop', 'wifi', 'wi-fi', 'email', 'online form', 'printer', 'internet', 'tablet', 'app', 'smartphone', 'upi', 'password', 'online payment', 'scam'],
    strong: ['video call', 'whatsapp', 'tablet', 'laptop', 'wifi', 'printer', 'online form', 'smartphone', 'online payment'],
  },
  educational_support: {
    words: ['homework', 'maths', 'math', 'tuition', 'tutor', 'tutoring', 'exam', 'science', 'english', 'read', 'reading', 'school', 'college', 'algebra', 'class 8', 'class 10', 'career'],
    strong: ['homework', 'maths', 'tuition', 'tutor', 'exam', 'algebra'],
  },
  safe_accompaniment: {
    words: ['walk with me', 'accompany', 'accompaniment', 'alone at night', 'scared to walk', 'commute', 'metro', 'bus stop', 'wait with me', 'walk me', 'come with me', 'walk beside', 'appointment'],
    strong: ['walk with me', 'accompany', 'alone at night', 'walk me', 'wait with me', 'scared to walk'],
  },
  navigation_travel: {
    words: ['directions', 'route', 'guide', 'guidance', 'lost', 'commute', 'bus', 'metro', 'station', 'travel', 'how to reach', 'way to'],
    strong: ['directions', 'route', 'how to reach', 'lost'],
  },
  specialized_services: {
    words: ['electric', 'wiring', 'switchboard', 'socket', 'childcare', 'babysit', 'nurse', 'nursing', 'medical care', 'dressing', 'injection'],
    strong: ['electric', 'wiring', 'switchboard', 'childcare', 'babysit', 'nurse'],
  },
  other: { words: [] },
};

const HIGH_WORDS = [
  'urgent', 'urgently', 'asap', 'as soon as possible', 'right now', 'immediately', 'today', 'tonight',
  'alone', 'fell', 'fallen', 'bleeding', 'fever', 'pain', 'medicine is finished', 'running out',
  'cannot wait', "can't wait", 'worried', 'emergency', 'critical',
];
const SOON_WORDS = ['soon', 'within', 'tomorrow', 'this evening', 'this morning', 'afternoon', 'in an hour', 'in a few hours'];
const PROFESSIONAL_WORDS = ['prescription', 'medicine', 'medicines', 'bp', 'blood pressure', 'sugar', 'diabetes', 'injury', 'wound', 'dizzy', 'dizziness', 'chest', 'doctor', 'therapy', 'physio'];

function countHits(text: string, words: string[]): number {
  const lower = ` ${text.toLowerCase()} `;
  return words.reduce((total, word) => (lower.includes(word) && !['read', 'app', 'table', 'lift', 'drop', 'door', 'fan', 'bus'].includes(word) ? total + 1 : lower.includes(word) ? total + 0.6 : total), 0);
}

function capitalizeTitle(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function draftTitle(category: CategoryId, description: string): string {
  const cleaned = description.trim().replace(/\s+/g, ' ').replace(/[.!?]+$/, '');
  if (cleaned.length < 8) {
    const def = getCategory(category);
    return def.id === 'other' ? 'A little help from a neighbour' : `${def.short} help needed`;
  }
  let text = cleaned
    .replace(/^(hi|hello|hey)[,!.\s]+/i, '')
    .replace(/^(i|we)\s+(really\s+|urgently\s+)?(need|would like|want|am looking for)\s+(some\s+|a\s+|an\s+)?/i, '')
    .replace(/^(please\s+|kindly\s+)/i, '')
    .replace(/^help\s+(me\s+)?(with\s+|to\s+)?/i, '');
  const firstSentence = text.split(/[.!?]/)[0]?.trim() || cleaned;
  text = firstSentence.split(/\s+/).slice(0, 9).join(' ').replace(/[,;:]$/, '');
  const title = capitalizeTitle(text || `${getCategory(category).short} help needed`);
  return title.length > 80 ? title.slice(0, 77).trimEnd() + '…' : title;
}

function emergencySuggestion(cat: SosCategory, risk: string): AiSuggestion {
  return {
    category: 'medical_emergency',
    priority: 'high',
    urgency: 'critical',
    confidence: 0.96,
    summary:
      cat === 'medical'
        ? 'This sounds like it could be a medical emergency. We won’t wait for volunteer matching — call 112 and alert nearby volunteers from SOS.'
        : `This sounds like an immediate ${cat === 'fire' ? 'fire or electrical' : 'personal safety'} emergency. Call 112 first and use SOS to alert nearby volunteers.`,
    skills: cat === 'medical' ? ['First aid', 'CPR'] : [],
    risks: [risk, 'Do not wait for volunteer matching'],
    professionalAssistance: true,
    safetyNote: 'HelpX cannot send an ambulance, police or fire service. Calling 112 is the fastest way to get official help.',
    emergency: true,
    sosCategory: cat,
    source: 'rules',
  };
}

/** Local keyword classifier — also the fallback when the backend classifier is unreachable. */
export function classifyRules(chosenCategory: CategoryId, rawDescription: string): AiSuggestion {
  const description = rawDescription.trim();
  const lower = description.toLowerCase();

  const emergency = emergencyCheck(description);
  if (emergency) return emergencySuggestion(emergency.sosCategory, emergency.risk);
  if (chosenCategory === 'medical_emergency') return emergencySuggestion('medical', 'Possible medical emergency');

  const scores = CATEGORIES.filter((c) => c.id !== 'other').map((c) => {
    const kw = CATEGORY_KEYWORDS[c.id as CategoryId];
    if (!kw) return { id: c.id, score: 0 };
    return { id: c.id, score: countHits(lower, kw.strong ?? []) * 2 + countHits(lower, kw.words) };
  });
  scores.sort((a, b) => b.score - a.score);
  const best = scores[0];
  const selected = getCategory(chosenCategory);
  let category: CategoryId = chosenCategory;
  if (chosenCategory === 'other' && best && best.score >= 1) {
    category = best.id as CategoryId;
  } else if (chosenCategory !== 'other' && best && best.id !== chosenCategory && best.score >= 3) {
    category = best.id as CategoryId;
  }
  const def = getCategory(category);

  // Priority: category floor + language cues. The classifier can raise, never drop the floor.
  let priority: Priority = def.minPriority;
  const highHits = HIGH_WORDS.filter((w) => lower.includes(w));
  const soonHits = SOON_WORDS.filter((w) => lower.includes(w));
  const raise = (to: Priority) => {
    if (PRIORITY_ORDER[to] > PRIORITY_ORDER[priority]) priority = to;
  };
  if (soonHits.length > 0) raise('medium');
  if (highHits.length >= 2 || highHits.some((w) => ['urgent', 'urgently', 'asap', 'as soon as possible', 'right now', 'immediately', 'medicine is finished', 'running out', 'bleeding', 'chest'].includes(w))) {
    raise('high');
  } else if (highHits.length === 1) {
    raise('medium');
  }
  if (def.id === 'grocery_household' && /upstairs|second floor|third floor|no lift|lift is not working/i.test(lower)) raise('medium');
  if (def.id === 'safe_accompaniment' && /night|dark|alone/i.test(lower)) raise('high');

  const urgency: Urgency = priority === 'high' ? 'high' : soonHits.length > 0 ? 'high' : def.minPriority === 'medium' ? 'normal' : 'low';

  const risks: string[] = [];
  if (/stairs|upstairs|floor|lift/i.test(lower)) risks.push('Stairs or heavy lifting');
  if (/night|dark|alone/i.test(lower)) risks.push('Person may be alone');
  if (/elderly|grandma|grandmother|grandpa|grandfather|senior/i.test(lower)) risks.push('Older adult');
  if (/child|daughter|son|kid|class \d|minor|school/i.test(lower)) risks.push('A child may be present');
  if (/medicine|prescription|tablet|bp|blood pressure|sugar/i.test(lower)) risks.push('Medication timing');
  if (/market|shop|pharmacy/i.test(lower)) risks.push('Public place');
  if (risks.length === 0) risks.push('No urgent risks detected');

  const skills = new Set(def.skills);
  if (/medicine|first aid|injury|fever|pain/i.test(lower)) skills.add('First aid');
  if (/carry|heavy|sofa|furniture|shift/i.test(lower)) skills.add('Physical assistance');

  const professionalAssistance = PROFESSIONAL_WORDS.some((w) => lower.includes(w)) || category === 'specialized_services';
  const strong = best && best.id === category && best.score >= 3;
  const confidence = Math.min(0.94, Math.round((strong ? 0.86 : category === chosenCategory ? 0.82 : 0.74) * 100) / 100);

  let summary = `This reads like “${def.short}”. `;
  if (category !== chosenCategory) summary += `We noticed ${def.label.toLowerCase()} cues in your description, so we suggested that instead. `;
  if (priority !== def.minPriority) summary += `Time-sensitive words (“${(highHits[0] || soonHits[0] || 'timing')}”) nudged the suggestion to ${priority} priority. `;
  else if (def.minPriority === 'medium') summary += 'This category starts at Medium priority to keep expectations clear. ';
  else summary += 'Nothing here suggests it needs High priority. ';
  summary += 'You can change the category and priority before posting.';

  const safetyNote = professionalAssistance
    ? 'This does not look like an emergency, but a health, electrical or childcare task is best handled with a verified qualification — HelpX only matches volunteers who hold one.'
    : 'If anything changes and someone is in immediate danger, stop and call 112.';

  return {
    category,
    priority,
    urgency,
    confidence,
    summary,
    skills: Array.from(skills).slice(0, 4),
    risks,
    professionalAssistance,
    safetyNote,
    emergency: false,
    source: 'rules',
  };
}

/** Converts a backend ClassificationRead into the view-model suggestion. */
export function classificationToSuggestion(c: ClassificationRead, chosenCategory?: CategoryId): AiSuggestion {
  const slug = (c.category?.slug ?? c.suggested_category_slug ?? 'other') as CategoryId;
  const def = getCategory(slug);
  const isEmergency = Boolean(c.category?.is_emergency) || slug === 'medical_emergency';
  if (isEmergency) {
    const sosCategory: SosCategory = /\bfire|gas|smoke|wire|electric/i.test(`${c.explanation} ${c.subcategory ?? ''}`) ? 'fire' : 'medical';
    return {
      category: 'medical_emergency',
      priority: 'high',
      urgency: 'critical',
      confidence: c.confidence ?? 0.9,
      summary: c.explanation || 'This sounds like an emergency. Call 112 and alert nearby volunteers from SOS.',
      skills: c.required_skills.map(skillLabel),
      risks: c.risk_indicators.length ? c.risk_indicators : ['Do not wait for volunteer matching'],
      professionalAssistance: true,
      safetyNote: 'HelpX cannot send an ambulance, police or fire service. Calling 112 is the fastest way to get official help.',
      emergency: true,
      sosCategory,
      source: 'backend',
      classificationId: c.id,
      fallbackUsed: c.fallback_used,
    };
  }
  const priority = (c.priority_tier ?? def.minPriority) as Priority;
  let urgency: Urgency = c.urgency ?? (priority === 'high' ? 'high' : priority === 'medium' ? 'normal' : 'low');
  if (priority === 'high' && (urgency === 'low' || urgency === 'normal')) urgency = 'high';
  const floor = PRIORITY_ORDER[def.minPriority];
  const finalPriority = PRIORITY_ORDER[priority] >= floor ? priority : def.minPriority;
  return {
    category: slug,
    priority: finalPriority,
    urgency,
    confidence: c.confidence ?? 0.7,
    summary: c.explanation || `This reads like “${def.short}”. You can change the category and priority before posting.`,
    skills: (c.required_skills.length ? c.required_skills : []).map(skillLabel).slice(0, 5),
    risks: c.risk_indicators,
    professionalAssistance: c.professional_assistance_recommended,
    safetyNote: c.professional_assistance_recommended
      ? 'This does not look like an emergency, but it may need a verified qualification or professional. HelpX only matches volunteers who meet the requirement.'
      : 'If anything changes and someone is in immediate danger, stop and call 112.',
    emergency: false,
    source: 'backend',
    classificationId: c.id,
    clarificationQuestion: c.clarification_required ? c.clarification_question ?? null : null,
    fallbackUsed: c.fallback_used,
    ...(chosenCategory && chosenCategory !== slug ? {} : {}),
  };
}

/**
 * Classifies a request: emergency pre-check first, then backend AI, then local fallback.
 * Never throws.
 */
export async function classifyRequest(chosenCategory: CategoryId, rawDescription: string): Promise<AiSuggestion> {
  const description = rawDescription.trim();
  const emergency = emergencyCheck(description);
  if (emergency) return emergencySuggestion(emergency.sosCategory, emergency.risk);
  if (chosenCategory === 'medical_emergency') return emergencySuggestion('medical', 'Possible medical emergency');
  try {
    const res = await apiFetch<ClassificationRead>('/ai/classify', { method: 'POST', body: { text: description } });
    const suggestion = classificationToSuggestion(res, chosenCategory);
    // The backend may also flag emergency wording; never downgrade our own pre-check.
    if (suggestion.emergency) return suggestion;
    return suggestion;
  } catch {
    const fallback = classifyRules(chosenCategory, description);
    return { ...fallback, fallbackUsed: true };
  }
}

export function emergencyLabel(cat: SosCategory): string {
  return cat === 'medical' ? 'Medical emergency' : cat === 'fire' ? 'Fire or electrical hazard' : cat === 'personal_safety' ? 'Personal safety' : cat === 'accident' ? 'Accident' : 'Emergency';
}

export { EMERGENCY_CATEGORY, CATEGORIES };
