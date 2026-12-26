import {
  useCallback,
  useEffect,
  useId,
  useRef,
  type ButtonHTMLAttributes,
  type CSSProperties,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react';
import { createPortal } from 'react-dom';
import { AlertCircle, CheckCircle2, Info, Star, X } from 'lucide-react';
import { cn } from '../lib/utils';
import { useToastStore } from '../store/useToast';

/* ─────────────────────────────── Logo ─────────────────────────────── */

export function Logo({
  tone = 'dark',
  size = 'md',
  className,
}: {
  tone?: 'dark' | 'light';
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}) {
  return (
    <span className={cn('logo', `logo--${tone}`, `logo--${size}`, className)} aria-label="HelpX">
      <span className="logo__mark" aria-hidden>
        <svg viewBox="0 0 40 40" fill="none">
          <rect width="40" height="40" rx="13" className="logo__mark-bg" />
          <path
            d="M20 29.4c-.5 0-1-.1-1.4-.4C13.7 25.5 9.4 22.4 9.4 17.7c0-3 2.3-5.4 5.3-5.4 2 0 3.9 1 4.9 2.7.4.6 1.4.6 1.8 0 1-1.7 2.9-2.7 4.9-2.7 3 0 5.3 2.4 5.3 5.4 0 4.7-4.3 7.8-9.2 11.3-.4.3-.9.4-1.4.4Z"
            className="logo__heart"
          />
          <circle cx="30.2" cy="9.8" r="3.2" fill="#F2A93B" />
          <path d="M18.8 18.4h2.4v2.4h2.4v2.4h-2.4v2.4h-2.4v-2.4h-2.4v-2.4h2.4v-2.4Z" fill="#F2A93B" opacity=".95" />
        </svg>
      </span>
      <span className="logo__word">
        Help<span>X</span>
      </span>
    </span>
  );
}

/* ─────────────────────────────── Avatar ─────────────────────────────── */

export function Avatar({
  name,
  initials,
  color,
  size = 'md',
  className,
  style,
}: {
  name?: string;
  initials?: string;
  color?: string;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  className?: string;
  style?: CSSProperties;
}) {
  const text =
    initials ??
    name
      ?.trim()
      .split(/\s+/)
      .map((p) => p[0])
      .slice(0, 2)
      .join('')
      .toUpperCase() ??
    'HX';
  return (
    <span
      className={cn('avatar', `avatar--${size}`, className)}
      style={{ background: color ?? 'var(--forest-600)', ...style }}
      aria-label={name}
      role={name ? 'img' : undefined}
    >
      {text}
    </span>
  );
}

/* ─────────────────────────────── Button ─────────────────────────────── */

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'dark' | 'danger' | 'danger-soft' | 'gold' | 'white' | 'outline-light';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: 'sm' | 'md' | 'lg';
  block?: boolean;
  loading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

export function Button({
  variant = 'primary',
  size = 'md',
  block,
  loading,
  leftIcon,
  rightIcon,
  className,
  children,
  type = 'button',
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cn('btn', `btn--${variant}`, `btn--${size}`, block && 'btn--block', loading && 'is-loading', className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? <Spinner size={16} className="btn__spinner" /> : leftIcon ? <span className="btn__icon">{leftIcon}</span> : null}
      {children && <span className="btn__label">{children}</span>}
      {!loading && rightIcon && <span className="btn__icon btn__icon--right">{rightIcon}</span>}
    </button>
  );
}

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  variant?: 'plain' | 'soft' | 'danger';
  size?: 'sm' | 'md';
}

export function IconButton({ label, variant = 'plain', size = 'md', className, children, type = 'button', ...rest }: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={cn('icon-btn', `icon-btn--${variant}`, `icon-btn--${size}`, className)}
      {...rest}
    >
      {children}
    </button>
  );
}

/* ─────────────────────────────── Form bits ─────────────────────────────── */

export function Field({
  label,
  hint,
  error,
  optional,
  htmlFor,
  children,
  className,
}: {
  label?: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  optional?: boolean;
  htmlFor?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('field', Boolean(error) && 'field--error', className)}>
      {label && (
        <div className="field__top">
          <label className="field__label" htmlFor={htmlFor}>
            {label}
          </label>
          {optional && <span className="field__optional">Optional</span>}
        </div>
      )}
      {children}
      {error ? <p className="field__error">{error}</p> : hint ? <p className="field__hint">{hint}</p> : null}
    </div>
  );
}

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn('input', className)} {...rest} />;
}

export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn('input', 'textarea', className)} {...rest} />;
}

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn('input', 'select', className)} {...rest}>
      {children}
    </select>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  description,
  disabled,
  className,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: ReactNode;
  description?: ReactNode;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <label className={cn('toggle-row', disabled && 'is-disabled', className)}>
      {(label || description) && (
        <span className="toggle-row__copy">
          {label && <span className="toggle-row__label">{label}</span>}
          {description && <span className="toggle-row__desc">{description}</span>}
        </span>
      )}
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={typeof label === 'string' ? label : 'Toggle'}
        disabled={disabled}
        className={cn('switch', checked && 'is-on')}
        onClick={() => !disabled && onChange(!checked)}
      >
        <span className="switch__thumb" />
      </button>
    </label>
  );
}

/* ─────────────────────────────── Segmented ─────────────────────────────── */

export interface SegOption<T extends string> {
  value: T;
  label: ReactNode;
  count?: number;
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  size = 'md',
  ariaLabel,
  className,
}: {
  options: SegOption<T>[];
  value: T;
  onChange: (value: T) => void;
  size?: 'sm' | 'md';
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <div className={cn('segmented', `segmented--${size}`, className)} role="tablist" aria-label={ariaLabel}>
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          role="tab"
          aria-selected={value === opt.value}
          className={cn('segmented__item', value === opt.value && 'is-active')}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
          {typeof opt.count === 'number' && <span className="segmented__count">{opt.count}</span>}
        </button>
      ))}
    </div>
  );
}

/* ─────────────────────────────── Stars ─────────────────────────────── */

export function Stars({
  value,
  onChange,
  size = 20,
  label = 'Rating',
}: {
  value: number;
  onChange?: (value: number) => void;
  size?: number;
  label?: string;
}) {
  const interactive = Boolean(onChange);
  return (
    <div className={cn('stars', interactive && 'stars--interactive')} role={interactive ? 'radiogroup' : 'img'} aria-label={`${label}: ${value} out of 5`}>
      {[1, 2, 3, 4, 5].map((n) => {
        const star = (
          <Star
            size={size}
            strokeWidth={1.8}
            className={cn('star', n <= value && 'is-filled')}
            fill={n <= value ? 'currentColor' : 'none'}
          />
        );
        return interactive ? (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={value === n}
            aria-label={`${n} star${n > 1 ? 's' : ''}`}
            className="star-btn"
            onClick={() => onChange?.(n)}
          >
            {star}
          </button>
        ) : (
          <span key={n}>{star}</span>
        );
      })}
    </div>
  );
}

/* ─────────────────────────────── Modal ─────────────────────────────── */

export function Modal({
  open,
  onClose,
  title,
  eyebrow,
  subtitle,
  children,
  footer,
  size = 'md',
  className,
  hideClose = false,
}: {
  open: boolean;
  onClose: () => void;
  title?: ReactNode;
  eyebrow?: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: 'sm' | 'md' | 'lg' | 'xl';
  className?: string;
  hideClose?: boolean;
}) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);

  const close = useCallback(() => onClose(), [onClose]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const timer = window.setTimeout(() => {
      const focusable = panelRef.current?.querySelector<HTMLElement>(
        'input:not([type="hidden"]), textarea, select, button:not(.modal__close)',
      );
      focusable?.focus({ preventScroll: true });
    }, 40);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = prev;
      window.clearTimeout(timer);
    };
  }, [open, close]);

  if (!open) return null;

  return createPortal(
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        className={cn('modal', `modal--${size}`, className)}
      >
        {(title || !hideClose) && (
          <header className="modal__head">
            <div className="modal__head-copy">
              {eyebrow && <p className="eyebrow">{eyebrow}</p>}
              {title && (
                <h2 id={titleId} className="modal__title">
                  {title}
                </h2>
              )}
              {subtitle && <p className="modal__subtitle">{subtitle}</p>}
            </div>
            {!hideClose && (
              <IconButton label="Close dialog" className="modal__close" onClick={close}>
                <X size={19} />
              </IconButton>
            )}
          </header>
        )}
        <div className="modal__body">{children}</div>
        {footer && <footer className="modal__foot">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}

/* ─────────────────────────────── States ─────────────────────────────── */

export function EmptyState({
  icon,
  title,
  body,
  action,
  tone = 'neutral',
  className,
}: {
  icon?: ReactNode;
  title: ReactNode;
  body?: ReactNode;
  action?: ReactNode;
  tone?: 'neutral' | 'coral' | 'emerald';
  className?: string;
}) {
  return (
    <div className={cn('empty-state', `empty-state--${tone}`, className)}>
      {icon && <div className="empty-state__icon">{icon}</div>}
      <h3 className="empty-state__title">{title}</h3>
      {body && <p className="empty-state__body">{body}</p>}
      {action && <div className="empty-state__action">{action}</div>}
    </div>
  );
}

export function InlineNotice({
  tone = 'info',
  icon,
  title,
  children,
  className,
}: {
  tone?: 'info' | 'success' | 'warning' | 'danger' | 'neutral';
  icon?: ReactNode;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('notice', `notice--${tone}`, className)}>
      {icon && <span className="notice__icon">{icon}</span>}
      <div className="notice__copy">
        {title && <p className="notice__title">{title}</p>}
        {children && <div className="notice__body">{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ size = 18, className }: { size?: number; className?: string }) {
  return <span className={cn('spinner', className)} style={{ width: size, height: size }} aria-hidden />;
}

/* ─────────────────────────────── Toast host ─────────────────────────────── */

export function ToastHost() {
  const items = useToastStore((s) => s.items);
  const remove = useToastStore((s) => s.remove);
  return createPortal(
    <div className="toast-host" aria-live="polite" aria-atomic="false">
      {items.map((item) => {
        const Icon = item.tone === 'success' ? CheckCircle2 : item.tone === 'error' ? AlertCircle : Info;
        return (
          <div key={item.id} className={cn('toast', `toast--${item.tone}`)} role="status">
            <Icon size={18} className="toast__icon" />
            <span className="toast__msg">{item.message}</span>
            <button type="button" className="toast__close" aria-label="Dismiss notification" onClick={() => remove(item.id)}>
              <X size={15} />
            </button>
          </div>
        );
      })}
    </div>,
    document.body,
  );
}
