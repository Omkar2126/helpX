import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { cn } from '../../lib/utils';

export function AdminHead({
  eyebrow,
  title,
  lede,
  actions,
}: {
  eyebrow: string;
  title: ReactNode;
  lede?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="admin-head">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1 className="admin-title">{title}</h1>
        {lede && <p className="admin-lede">{lede}</p>}
      </div>
      {actions && <div className="admin-head__actions">{actions}</div>}
    </header>
  );
}

export function AdminStat({
  label,
  value,
  hint,
  icon,
  tone = 'emerald',
  to,
  onClick,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: 'emerald' | 'gold' | 'coral' | 'violet' | 'sky' | 'ink';
  to?: string;
  onClick?: () => void;
}) {
  const inner = (
    <>
      <span className={cn('admin-stat__icon', `admin-stat__icon--${tone}`)}>{icon}</span>
      <span className="admin-stat__copy">
        <span className="admin-stat__label">{label}</span>
        <b className="admin-stat__value">{value}</b>
        {hint && <span className="admin-stat__hint">{hint}</span>}
      </span>
    </>
  );
  if (to) {
    return (
      <Link to={to} className={cn('admin-stat', 'admin-stat--link', `admin-stat--${tone}`)}>
        {inner}
      </Link>
    );
  }
  if (onClick) {
    return (
      <button type="button" className={cn('admin-stat', 'admin-stat--link', `admin-stat--${tone}`)} onClick={onClick}>
        {inner}
      </button>
    );
  }
  return <div className={cn('admin-stat', `admin-stat--${tone}`)}>{inner}</div>;
}
