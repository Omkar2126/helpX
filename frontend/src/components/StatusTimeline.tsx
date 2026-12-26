import { Check } from 'lucide-react';
import { cn, formatTime } from '../lib/utils';

export interface TimelineStep {
  label: string;
  detail?: string;
  at?: string;
  state: 'done' | 'current' | 'upcoming' | 'danger';
}

export function StatusTimeline({
  steps,
  variant = 'horizontal',
  className,
}: {
  steps: TimelineStep[];
  variant?: 'horizontal' | 'vertical';
  className?: string;
}) {
  return (
    <ol className={cn('timeline', `timeline--${variant}`, className)}>
      {steps.map((step, i) => (
        <li key={`${step.label}-${i}`} className={cn('timeline__step', `is-${step.state}`, i === steps.length - 1 && 'is-last')}>
          <div className="timeline__rail" aria-hidden>
            <span className="timeline__marker">
              {step.state === 'done' ? <Check size={12} strokeWidth={3} /> : <span className="timeline__dot" />}
            </span>
            {i < steps.length - 1 && <span className="timeline__line" />}
          </div>
          <div className="timeline__copy">
            <span className="timeline__label">{step.label}</span>
            {step.detail && <span className="timeline__detail">{step.detail}</span>}
            {step.at && <span className="timeline__time">{formatTime(step.at)}</span>}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function timelineFromStates(steps: Array<{ label: string; detail?: string; at?: string }>, currentIndex: number): TimelineStep[] {
  return steps.map((s, i) => ({
    ...s,
    state: i < currentIndex ? 'done' : i === currentIndex ? 'current' : 'upcoming',
  }));
}
