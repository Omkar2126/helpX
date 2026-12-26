import {
  Accessibility,
  AlertTriangle,
  BookOpen,
  Flame,
  HeartHandshake,
  HeartPulse,
  HelpCircle,
  Home,
  Map as MapIcon,
  Shield as ShieldIcon,
  ShieldAlert,
  ShoppingBasket,
  Siren,
  Smartphone,
  Sparkles,
  Wrench,
  type LucideIcon,
} from 'lucide-react';
import type { CategoryId, Priority, RequestStatus, SosCategory } from '../types';
import { cn } from '../lib/utils';

const CATEGORY_ICONS: Record<CategoryId, LucideIcon> = {
  medical_emergency: AlertTriangle,
  elderly_assistance: HeartHandshake,
  daily_assistance: Home,
  educational_support: BookOpen,
  digital_literacy: Smartphone,
  grocery_household: ShoppingBasket,
  accessibility_assistance: Accessibility,
  navigation_travel: MapIcon,
  safe_accompaniment: ShieldIcon,
  specialized_services: Wrench,
  other: HelpCircle,
};

/** Icons mirrored from the backend category.icon field (GET /categories). */
const ICON_BY_NAME: Record<string, LucideIcon> = {
  home: Home,
  heart: HeartHandshake,
  'heart-handshake': HeartHandshake,
  book: BookOpen,
  smartphone: Smartphone,
  'shopping-bag': ShoppingBasket,
  shopping_basket: ShoppingBasket,
  accessibility: Accessibility,
  map: MapIcon,
  shield: ShieldIcon,
  tool: Wrench,
  'alert-triangle': AlertTriangle,
  'help-circle': HelpCircle,
  sparkles: Sparkles,
};

export function CategoryGlyph({
  category,
  icon,
  size = 'md',
  className,
}: {
  category: CategoryId;
  /** Optional backend icon name; overrides the static mapping. */
  icon?: string | null;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}) {
  const Icon = (icon && ICON_BY_NAME[icon]) || CATEGORY_ICONS[category] || Sparkles;
  return (
    <span className={cn('cat-glyph', `cat-glyph--${categoryTone(category)}`, `cat-glyph--${size}`, className)} aria-hidden>
      <Icon strokeWidth={2} />
    </span>
  );
}

export function categoryTone(category: CategoryId): string {
  const tones: Record<CategoryId, string> = {
    medical_emergency: 'rose',
    elderly_assistance: 'amber',
    daily_assistance: 'orange',
    educational_support: 'teal',
    digital_literacy: 'violet',
    grocery_household: 'emerald',
    accessibility_assistance: 'sky',
    navigation_travel: 'lime',
    safe_accompaniment: 'rose',
    specialized_services: 'sky',
    other: 'teal',
  };
  return tones[category] ?? 'teal';
}

const STATUS_LABELS: Record<RequestStatus, string> = {
  open: 'Finding volunteers',
  offers: 'Volunteers interested',
  assigned: 'Volunteer confirmed',
  in_progress: 'Help in progress',
  awaiting_confirmation: 'Awaiting your confirmation',
  completed: 'Completed',
  cancelled: 'Cancelled',
  expired: 'Expired',
  disputed: 'In review',
};

const STATUS_TONES: Record<RequestStatus, string> = {
  open: 'sky',
  offers: 'violet',
  assigned: 'emerald',
  in_progress: 'emerald',
  awaiting_confirmation: 'amber',
  completed: 'emerald',
  cancelled: 'neutral',
  expired: 'neutral',
  disputed: 'rose',
};

export function StatusBadge({ status, className }: { status: RequestStatus; className?: string }) {
  return (
    <span className={cn('status-badge', `tone-${STATUS_TONES[status]}`, className)}>
      <span className="status-badge__dot" />
      {STATUS_LABELS[status]}
    </span>
  );
}

export function requestStatusLabel(status: RequestStatus): string {
  return STATUS_LABELS[status];
}

export function requestStatusTone(status: RequestStatus): string {
  return STATUS_TONES[status];
}

export function PriorityBadge({
  priority,
  className,
  withDot = true,
}: {
  priority: Priority;
  className?: string;
  withDot?: boolean;
}) {
  return (
    <span className={cn('priority-badge', `priority-badge--${priority}`, className)}>
      {withDot && <span className="priority-badge__dot" />}
      {priority === 'high' ? 'High priority' : priority === 'medium' ? 'Medium priority' : 'Low priority'}
    </span>
  );
}

export function SOSGlyph({ category, size = 'md' }: { category: SosCategory; size?: 'sm' | 'md' | 'lg' }) {
  const Icon =
    category === 'medical'
      ? HeartPulse
      : category === 'fire'
        ? Flame
        : category === 'personal_safety'
          ? ShieldAlert
          : category === 'accident'
            ? AlertTriangle
            : Siren;
  return (
    <span className={cn('sos-glyph', `sos-glyph--${size}`)} aria-hidden>
      <Icon strokeWidth={2.2} />
    </span>
  );
}
