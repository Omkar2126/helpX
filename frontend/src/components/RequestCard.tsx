import { ArrowUpRight, Clock, MapPin, ShieldCheck, Sparkles } from 'lucide-react';
import type { HelpRequest } from '../types';
import { getCategory } from '../data/catalog';
import { CategoryGlyph, PriorityBadge } from './glyphs';
import { cn, formatElapsed, timeAgo } from '../lib/utils';

export function RequestCard({
  request,
  onOpen,
  onHover,
}: {
  request: HelpRequest;
  onOpen: () => void;
  onHover?: (hovering: boolean) => void;
}) {
  const def = getCategory(request.category);
  const skills = request.ai?.skills?.length ? request.ai.skills : def.skills;
  return (
    <button
      type="button"
      className={cn('request-card', `request-card--${request.priority}`)}
      onClick={onOpen}
      onMouseEnter={() => onHover?.(true)}
      onMouseLeave={() => onHover?.(false)}
    >
      <div className="request-card__head">
        <CategoryGlyph category={request.category} size="md" />
        <div className="request-card__title-wrap">
          <span className="request-card__kicker">
            {def.label} <span className="dot-sep">·</span> {timeAgo(request.createdAt)}
          </span>
          <h3 className="request-card__title">{request.title}</h3>
        </div>
        <PriorityBadge priority={request.priority} />
      </div>
      <p className="request-card__desc">{request.description}</p>
      <div className="request-card__meta">
        <span className="meta-chip">
          <MapPin size={14} /> {request.area}
          {typeof request.distanceKm === 'number' && <b>· {request.distanceKm} km</b>}
        </span>
        <span className="meta-chip meta-chip--soft">
          <Clock size={14} /> {request.scheduledFor ? `Scheduled ${timeAgo(request.scheduledFor)}` : 'Flexible today'}
        </span>
      </div>
      <div className="request-card__skills">
        <span className="request-card__skills-label">
          <Sparkles size={13} /> Skills that help
        </span>
        {skills.slice(0, 3).map((s) => (
          <span key={s} className="skill-chip">
            {s}
          </span>
        ))}
      </div>
      <footer className="request-card__foot">
        <span className="request-card__points">
          <b>+{request.pointsValue}</b> points on completion
        </span>
        <span className="request-card__cta">
          View &amp; offer <ArrowUpRight size={16} />
        </span>
      </footer>
    </button>
  );
}
