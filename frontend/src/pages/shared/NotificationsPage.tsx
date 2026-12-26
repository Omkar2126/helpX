import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Award,
  Bell,
  BellOff,
  CheckCheck,
  FileCheck2,
  HeartHandshake,
  ShieldAlert,
  Siren,
  Sparkles,
  Star,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';
import { Button, EmptyState, Segmented } from '../../components/ui';
import { cn, formatDate, timeAgo } from '../../lib/utils';
import type { AppNotification } from '../../types';

const KIND_META: Record<AppNotification['kind'], { icon: typeof Bell; tone: string; label: string }> = {
  sos: { icon: Siren, tone: 'coral', label: 'SOS' },
  safety: { icon: ShieldAlert, tone: 'coral', label: 'Safety' },
  task: { icon: HeartHandshake, tone: 'emerald', label: 'Task' },
  offer: { icon: Sparkles, tone: 'violet', label: 'New match' },
  points: { icon: Award, tone: 'gold', label: 'Points' },
  verification: { icon: FileCheck2, tone: 'sky', label: 'Verification' },
  system: { icon: Bell, tone: 'neutral', label: 'HelpX' },
};

type Tab = 'all' | 'unread' | 'safety' | 'updates';

export function NotificationsPage({ audience }: { audience: 'citizen' | 'volunteer' }) {
  const navigate = useNavigate();
  const notifications = useAppStore((s) => s.notifications);
  const markNotificationRead = useAppStore((s) => s.markNotificationRead);
  const markAllRead = useAppStore((s) => s.markAllRead);
  const [tab, setTab] = useState<Tab>('all');

  const mine = useMemo(
    () =>
      notifications
        .filter((n) => n.audience === audience)
        .sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()),
    [notifications, audience],
  );

  const unread = mine.filter((n) => !n.read).length;
  const safety = mine.filter((n) => n.kind === 'sos' || n.kind === 'safety').length;

  const filtered = mine.filter((n) => {
    if (tab === 'unread') return !n.read;
    if (tab === 'safety') return n.kind === 'sos' || n.kind === 'safety';
    if (tab === 'updates') return !['sos', 'safety'].includes(n.kind);
    return true;
  });

  // Group by day label
  const groups = useMemo(() => {
    const map = new Map<string, AppNotification[]>();
    filtered.forEach((n) => {
      const d = new Date(n.at);
      const today = new Date();
      const yest = new Date(Date.now() - 86_400_000);
      const key =
        d.toDateString() === today.toDateString()
          ? 'Today'
          : d.toDateString() === yest.toDateString()
            ? 'Yesterday'
            : formatDate(n.at);
      const arr = map.get(key) ?? [];
      arr.push(n);
      map.set(key, arr);
    });
    return Array.from(map.entries());
  }, [filtered]);

  return (
    <div className="page-stack">
      <header className="page-head">
        <div>
          <p className="eyebrow">Inbox</p>
          <h1 className="page-title">Notifications</h1>
          <p className="page-lede">
            {audience === 'citizen'
              ? 'Updates about your requests, volunteers, SOS alerts and verification.'
              : 'New matches nearby, SOS alerts, task updates, points and verification.'}{' '}
            {unread > 0 ? `${unread} unread.` : 'You’re all caught up.'}
          </p>
        </div>
        <Button variant="secondary" leftIcon={<CheckCheck size={16} />} disabled={unread === 0} onClick={() => markAllRead(audience)}>
          Mark all as read
        </Button>
      </header>

      <div className="notif-toolbar">
        <Segmented<Tab>
          ariaLabel="Filter notifications"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'all', label: 'All', count: mine.length },
            { value: 'unread', label: 'Unread', count: unread },
            { value: 'safety', label: 'SOS & safety', count: safety },
            { value: 'updates', label: 'Updates' },
          ]}
        />
        <span className="notif-toolbar__note">Prototype · no push or SMS delivery is connected</span>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={<BellOff size={26} />}
          title={tab === 'unread' ? 'No unread notifications' : 'Nothing here yet'}
          body={
            tab === 'unread'
              ? 'You’ve read everything. New updates will appear here.'
              : tab === 'safety'
                ? 'SOS and safety updates will appear here if anything is raised or reported.'
                : 'When something happens on HelpX, you’ll see it here.'
          }
          action={
            tab !== 'all' ? (
              <Button variant="secondary" onClick={() => setTab('all')}>
                View all notifications
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="notif-groups">
          {groups.map(([label, items]) => (
            <section key={label} className="notif-group">
              <h2 className="notif-group__label">{label}</h2>
              <ul className="notif-list">
                {items.map((n) => {
                  const meta = KIND_META[n.kind];
                  const Icon = meta.icon;
                  return (
                    <li key={n.id} className={cn('notif-item', !n.read && 'is-unread', `notif-item--${meta.tone}`)}>
                      <span className={cn('notif-item__icon', `tone-${meta.tone}`)}>
                        <Icon size={19} />
                      </span>
                      <div className="notif-item__copy">
                        <div className="notif-item__top">
                          <b>{n.title}</b>
                          <span className="notif-item__meta">
                            {!n.read && <span className="unread-dot" aria-label="Unread" />}
                            {timeAgo(n.at)}
                          </span>
                        </div>
                        <p>{n.body}</p>
                        <div className="notif-item__foot">
                          <span className={cn('mini-tag', `tone-${meta.tone}`)}>{meta.label}</span>
                          {n.link && (
                            <button
                              type="button"
                              className="text-link text-link--sm"
                              onClick={() => {
                                markNotificationRead(n.id);
                                if (n.link) navigate(n.link);
                              }}
                            >
                              Open <ArrowRight size={13} />
                            </button>
                          )}
                          {!n.read && !n.link && (
                            <button type="button" className="text-link text-link--sm" onClick={() => markNotificationRead(n.id)}>
                              Mark as read
                            </button>
                          )}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}

      <section className="card notif-prefs">
        <div className="notif-prefs__copy">
          <span className="notif-prefs__icon">
            <Star size={18} />
          </span>
          <div>
            <b>About notifications in this prototype</b>
            <p>
              Everything here is generated in your browser to show the flows. Real push notifications (Expo) are wired
              in the backend; no SMS is sent and no device tokens are registered by this frontend demo.
            </p>
          </div>
        </div>
        <Button variant="ghost" size="sm" rightIcon={<ArrowRight size={15} />} onClick={() => navigate(audience === 'citizen' ? '/citizen/profile' : '/volunteer/profile')}>
          Notification settings
        </Button>
      </section>
    </div>
  );
}
