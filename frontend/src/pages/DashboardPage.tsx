import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  ExternalLink,
  Inbox,
  Mail,
  MessageSquareReply,
  Percent,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { NavSection } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { CardSkeleton, Skeleton } from '../components/ui/Skeleton';

export const DashboardPage: React.FC<{ onNavigate: (section: NavSection) => void }> = ({
  onNavigate,
}) => {
  const { notify } = useToast();
  const { data: stats, loading, error, reload } = useAsync(() => api.getDashboardStats(), []);
  const [connectingGmail, setConnectingGmail] = useState(false);

  const handleConnectGmail = async () => {
    setConnectingGmail(true);
    try {
      const res = await api.getGmailAuthUrl(false);
      if (!res.configured || !res.auth_url) {
        notify('Google OAuth Not Configured Yet', 'warning', res.message);
        onNavigate('settings');
        return;
      }
      window.location.href = res.auth_url;
    } catch (err) {
      notify('OAuth Error', 'error', err instanceof Error ? err.message : 'Unable to start Gmail OAuth');
    } finally {
      setConnectingGmail(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
        </div>
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    );
  }

  if (error || !stats) {
    return (
      <EmptyState
        icon={<AlertTriangle className="h-6 w-6" />}
        title="Unable to load dashboard"
        description={error || 'Check that the backend API is running.'}
        action={<Button onClick={() => void reload()}>Retry</Button>}
      />
    );
  }

  const statCards = [
    {
      label: 'Actual Emails Sent',
      value: stats.real_emails_sent,
      sub: `Daily cap: ${stats.daily_send_used}/${stats.daily_send_limit}`,
      icon: Send,
      color: 'text-indigo-600 dark:text-indigo-400 bg-indigo-50 dark:bg-indigo-950/50',
    },
    {
      label: 'Incoming Emails & Replies',
      value: stats.total_replies_received,
      sub: stats.connected_accounts.length > 0 ? 'Synced from connected Gmail' : 'Connect Gmail to sync',
      icon: MessageSquareReply,
      color: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/50',
    },
    {
      label: 'Important Emails',
      value: stats.important_inbox_emails,
      sub: 'Prioritized by AI triage',
      icon: Inbox,
      color: 'text-sky-600 dark:text-sky-400 bg-sky-50 dark:bg-sky-950/50',
    },
    {
      label: 'Suspicious Emails',
      value: stats.suspicious_inbox_emails,
      sub: 'Flagged for phishing / injection',
      icon: ShieldAlert,
      color: 'text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/50',
    },
    {
      label: 'Pending Follow-ups',
      value: stats.pending_followups,
      sub:
        stats.overdue_followups > 0
          ? `${stats.overdue_followups} overdue awaiting review`
          : 'Auto-cancels on reply or bounce',
      icon: Clock,
      color: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/50',
    },
    {
      label: 'Outreach Response Rate',
      value: `${stats.outreach_response_rate_pct}%`,
      sub: 'Tracked conversations with replies',
      icon: Percent,
      color: 'text-violet-600 dark:text-violet-400 bg-violet-50 dark:bg-violet-950/50',
    },
  ];

  const syncLabel = stats.gmail_sync_status.startsWith('synced_')
    ? `Synced ${new Date(stats.gmail_sync_status.replace('synced_', '')).toLocaleString()}`
    : stats.gmail_sync_status === 'connected_not_synced'
    ? 'Connected (Not synced yet)'
    : stats.gmail_sync_status === 'oauth_not_configured'
    ? 'Gmail OAuth Setup Required'
    : 'Not Connected';

  return (
    <div className="space-y-6">
      {/* Live Integration Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <Badge
            variant={
              stats.ai_mode === 'live_gemini'
                ? 'emerald'
                : stats.ai_mode === 'mock_dev'
                ? 'amber'
                : 'rose'
            }
          >
            <Sparkles className="h-3 w-3" />
            AI:{' '}
            {stats.ai_mode === 'live_gemini'
              ? `Gemini (${stats.ai_model})`
              : stats.ai_mode === 'mock_dev'
              ? 'Developer Mock AI'
              : 'GEMINI_API_KEY Not Configured'}
          </Badge>
          <Badge variant={stats.email_mode === 'gmail_live' ? 'emerald' : 'sky'}>
            Gmail: {syncLabel}
          </Badge>
          {stats.excluded_demo_records > 0 && (
            <Badge variant="neutral">
              {stats.excluded_demo_records} legacy demo record(s) excluded from live stats
            </Badge>
          )}
        </div>
        <Button variant="ghost" size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => void reload()}>
          Refresh
        </Button>
      </div>

      {/* KPI Metrics Grid */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.label} className="hover:border-indigo-300/80 dark:hover:border-indigo-800 transition">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{card.label}</p>
                  <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
                    {card.value}
                  </p>
                  <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">{card.sub}</p>
                </div>
                <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${card.color}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      {/* Main Grid: Activity Chart + Connected Gmail Status & Quick Actions */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                Real Email Activity (Last 7 Days)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Computed strictly from actual database and synchronized Gmail activity
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => onNavigate('analytics')}>
              Full Analytics <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats.outreach_activity}>
                <defs>
                  <linearGradient id="sentGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#4f46e5" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="replyGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 12 }} stroke="#94a3b8" />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} stroke="#94a3b8" />
                <Tooltip
                  contentStyle={{
                    borderRadius: '12px',
                    border: '1px solid #334155',
                    backgroundColor: '#0f172a',
                    color: '#f8fafc',
                    fontSize: '12px',
                  }}
                />
                <Area type="monotone" dataKey="sent" name="Sent" stroke="#4f46e5" fill="url(#sentGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="replies" name="Inbound/Replies" stroke="#10b981" fill="url(#replyGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="followups" name="Follow-ups" stroke="#f59e0b" fillOpacity={0} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <div className="space-y-6">
          {/* Connected Gmail Account Card */}
          <Card>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Connected Gmail Account
              </h2>
              <button
                onClick={() => onNavigate('settings')}
                className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
              >
                Manage
              </button>
            </div>
            {stats.connected_accounts.length === 0 ? (
              <div className="space-y-3">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  No Gmail account connected yet. Authorize your personal Gmail account via Google OAuth 2.0 to sync real emails and enable sending.
                </p>
                <Button
                  size="sm"
                  className="w-full"
                  loading={connectingGmail}
                  icon={<ExternalLink className="h-4 w-4" />}
                  onClick={() => void handleConnectGmail()}
                >
                  Connect Gmail Account
                </Button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {stats.connected_accounts.map((acc) => (
                  <div
                    key={acc.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
                          <p className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                            {acc.email_address}
                          </p>
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {acc.last_synced_at
                            ? `Last sync: ${new Date(acc.last_synced_at).toLocaleString()}`
                            : 'Not synced yet'}
                        </p>
                      </div>
                      <Badge variant={acc.has_send_scope ? 'emerald' : 'sky'}>
                        {acc.has_send_scope ? 'Read & Send' : 'Read-Only'}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* AI Assistant Quick Actions */}
          <Card>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
              AI Assistant Quick Actions
            </h2>
            <div className="grid gap-2">
              {[
                { label: 'Draft Personalized Cold Email', section: 'outreach' as NavSection, icon: Send },
                { label: 'Discover Target Companies', section: 'discovery' as NavSection, icon: Building2 },
                { label: 'Triage Smart Inbox', section: 'inbox' as NavSection, icon: Inbox },
                { label: 'Generate Reply from Hint', section: 'replies' as NavSection, icon: MessageSquareReply },
              ].map((qa) => {
                const Icon = qa.icon;
                return (
                  <button
                    key={qa.label}
                    onClick={() => onNavigate(qa.section)}
                    className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-400 dark:hover:border-indigo-700 hover:bg-indigo-50/50 dark:hover:bg-indigo-950/30 transition"
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4 text-indigo-500" />
                      {qa.label}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                  </button>
                );
              })}
            </div>
          </Card>
        </div>
      </div>

      {/* Recent Email Activity */}
      <Card>
        <h2 className="text-base font-semibold text-slate-900 dark:text-white mb-4">
          Recent Email Activity
        </h2>
        {stats.recent_activity.length === 0 ? (
          <EmptyState
            icon={<Mail className="h-5 w-5" />}
            title="No real email activity yet"
            description="Connect your Gmail account via OAuth 2.0 and sync your inbox, or discover real companies and draft outreach emails."
            action={
              <div className="flex flex-wrap gap-2 justify-center">
                {stats.connected_accounts.length === 0 ? (
                  <Button size="sm" loading={connectingGmail} onClick={() => void handleConnectGmail()}>
                    Connect Gmail Account
                  </Button>
                ) : (
                  <Button size="sm" onClick={() => onNavigate('inbox')}>
                    Open Smart Inbox
                  </Button>
                )}
                <Button size="sm" variant="outline" onClick={() => onNavigate('discovery')}>
                  Discover Companies
                </Button>
              </div>
            }
          />
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {stats.recent_activity.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Badge variant="indigo">{item.type}</Badge>
                    <p className="text-sm font-medium text-slate-900 dark:text-white truncate">{item.title}</p>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 truncate">{item.subtitle}</p>
                </div>
                <div className="flex items-center gap-2.5">
                  <Badge
                    variant={
                      item.status === 'sent' || item.status === 'IMPORTANT'
                        ? 'emerald'
                        : item.status === 'SUSPICIOUS' || item.status === 'rejected'
                        ? 'rose'
                        : 'neutral'
                    }
                  >
                    {item.status}
                  </Badge>
                  <span className="text-xs text-slate-400">
                    {new Date(item.timestamp).toLocaleDateString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
