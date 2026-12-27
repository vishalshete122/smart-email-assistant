import React, { useEffect, useRef, useState } from 'react';
import {
  Archive,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Inbox,
  MessageSquareReply,
  MessagesSquare,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  Star,
} from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { InboxCategory, InboxMessage, NavSection, ThreadConversation } from '../types';
import { SafeEmailViewer } from '../components/SafeEmailViewer';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';

const CATEGORIES: { key: 'ALL' | InboxCategory; label: string }[] = [
  { key: 'ALL', label: 'All' },
  { key: 'IMPORTANT', label: 'Important' },
  { key: 'NORMAL', label: 'Normal' },
  { key: 'LOW_PRIORITY', label: 'Low Priority' },
  { key: 'SUSPICIOUS', label: 'Suspicious' },
];

export const InboxPage: React.FC<{
  onNavigate: (section: NavSection) => void;
  onReplyToMessage: (msg: InboxMessage) => void;
}> = ({ onNavigate, onReplyToMessage }) => {
  const { notify } = useToast();
  const [category, setCategory] = useState<'ALL' | InboxCategory>('ALL');
  const [search, setSearch] = useState('');
  const [includeArchived, setIncludeArchived] = useState(false);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<InboxMessage | null>(null);
  const [thread, setThread] = useState<ThreadConversation | null>(null);
  const [loadingThread, setLoadingThread] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [classifying, setClassifying] = useState(false);
  const [nextPageToken, setNextPageToken] = useState<string | null>(null);
  const syncInFlightRef = useRef(false);
  const classifyInFlightRef = useRef(false);

  const { data: accounts } = useAsync(() => api.listAccounts(), []);
  const { data, loading, reload } = useAsync(
    () => api.listInbox({ category, search, include_archived: includeArchived, page, page_size: 20 }),
    [category, search, includeArchived, page]
  );

  useEffect(() => {
    setPage(1);
  }, [category, search, includeArchived]);

  const loadThreadForMessage = async (msg: InboxMessage, refresh = false) => {
    if (!msg.thread_id) {
      setThread(null);
      return;
    }
    setLoadingThread(true);
    try {
      const conv = await api.getThread(msg.thread_id, refresh);
      setThread(conv);
    } catch {
      setThread(null);
    } finally {
      setLoadingThread(false);
    }
  };

  const handleSync = async (useNextPageToken = false) => {
    // Synchronous ref lock prevents rapid double-clicks from dispatching overlapping syncs
    if (syncInFlightRef.current || classifyInFlightRef.current) {
      return;
    }
    syncInFlightRef.current = true;
    setSyncing(true);
    try {
      const res = await api.syncInbox({
        max_results: 25,
        page_token: useNextPageToken ? nextPageToken || undefined : undefined,
      });
      setNextPageToken(res.next_page_token);
      notify(
        res.ai_classification_skipped ? 'Inbox Synced (AI Pending)' : 'Inbox Synchronized',
        res.ai_classification_skipped ? 'warning' : 'success',
        res.message
      );
      await reload();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to sync inbox';
      const isAlreadySyncing = msg.toLowerCase().includes('already in progress');
      notify(
        isAlreadySyncing ? 'Sync Already Running' : 'Sync Failed',
        isAlreadySyncing ? 'info' : 'error',
        msg
      );
    } finally {
      syncInFlightRef.current = false;
      setSyncing(false);
    }
  };

  const handleReclassify = async () => {
    if (classifyInFlightRef.current || syncInFlightRef.current) {
      return;
    }
    classifyInFlightRef.current = true;
    setClassifying(true);
    try {
      const updated = await api.classifyInbox();
      notify('AI Triage Complete', 'success', `Classified ${updated.length} message(s) using Gemini AI.`);
      await reload();
    } catch (err) {
      notify('AI Classification Error', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      classifyInFlightRef.current = false;
      setClassifying(false);
    }
  };

  const handleConnectGmail = async () => {
    try {
      const res = await api.getGmailAuthUrl(false);
      if (!res.configured || !res.auth_url) {
        notify('Google OAuth Not Configured', 'warning', res.message);
        onNavigate('settings');
        return;
      }
      window.location.href = res.auth_url;
    } catch (err) {
      notify('OAuth Error', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleToggle = async (
    msg: InboxMessage,
    patch: { is_important?: boolean; is_archived?: boolean; is_read?: boolean }
  ) => {
    try {
      const updated = await api.updateInboxMessage(msg.id, patch);
      if (selected?.id === msg.id) setSelected(updated);
      await reload();
      if (patch.is_archived !== undefined) {
        notify(patch.is_archived ? 'Archived email' : 'Restored email', 'info', 'Smart Inbox never auto-deletes emails.');
      }
    } catch (err) {
      notify('Update failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const catVariant = (cat: InboxCategory) => {
    if (cat === 'IMPORTANT') return 'emerald' as const;
    if (cat === 'SUSPICIOUS') return 'rose' as const;
    if (cat === 'LOW_PRIORITY') return 'neutral' as const;
    return 'sky' as const;
  };

  const hasConnectedAccount = (accounts?.length || 0) > 0;

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <Card padding={false} className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {CATEGORIES.map((c) => {
              const count =
                c.key === 'ALL'
                  ? Object.values(data?.category_counts || {}).reduce((a, b) => a + b, 0)
                  : data?.category_counts?.[c.key] || 0;
              return (
                <button
                  key={c.key}
                  onClick={() => setCategory(c.key)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                    category === c.key
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                  }`}
                >
                  {c.label} ({count})
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              loading={classifying}
              icon={<Sparkles className="h-3.5 w-3.5" />}
              onClick={() => void handleReclassify()}
              disabled={syncing || classifying || !data || data.items.length === 0}
            >
              {classifying ? 'Classifying...' : 'Classify with Gemini AI'}
            </Button>
            {nextPageToken && (
              <Button
                size="sm"
                variant="outline"
                loading={syncing}
                disabled={syncing || classifying}
                onClick={() => void handleSync(true)}
              >
                {syncing ? 'Syncing...' : 'Load Older from Gmail'}
              </Button>
            )}
            <Button
              size="sm"
              loading={syncing}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void handleSync(false)}
              disabled={!hasConnectedAccount || syncing || classifying}
            >
              {syncing ? 'Syncing...' : 'Sync Gmail Inbox'}
            </Button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              className="input-field pl-10 py-2"
              placeholder="Search sender, subject, AI summary, or body..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />
            Show archived
          </label>
        </div>
      </Card>

      {/* Master-Detail Split */}
      {loading ? (
        <div className="grid gap-4 lg:grid-cols-5">
          <div className="lg:col-span-2 space-y-2.5">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
          <Skeleton className="lg:col-span-3 h-96" />
        </div>
      ) : !hasConnectedAccount && (!data || data.items.length === 0) ? (
        <EmptyState
          icon={<Inbox className="h-6 w-6" />}
          title="Connect Your Gmail Account"
          description="Authorize your personal Gmail account with minimum read-only permissions via Google OAuth 2.0 to synchronize, summarize, and triage your real emails."
          action={
            <Button size="sm" icon={<ExternalLink className="h-4 w-4" />} onClick={() => void handleConnectGmail()}>
              Connect Gmail Account
            </Button>
          }
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={<Inbox className="h-6 w-6" />}
          title="No messages match your filter"
          description="Click Sync Gmail Inbox above to fetch your latest real emails from Gmail."
          action={
            <Button
              size="sm"
              onClick={() => void handleSync(false)}
              loading={syncing}
              disabled={syncing || classifying}
            >
              {syncing ? 'Syncing...' : 'Sync Gmail Inbox'}
            </Button>
          }
        />
      ) : (
        <div className="grid gap-5 lg:grid-cols-5 items-start">
          {/* Paginated Email List */}
          <div className="lg:col-span-2 space-y-2.5">
            {data.items.map((msg) => {
              const isSelected = selected?.id === msg.id;
              return (
                <button
                  key={msg.id}
                  onClick={() => {
                    setSelected(msg);
                    void loadThreadForMessage(msg, false);
                    if (!msg.is_read) void handleToggle(msg, { is_read: true });
                  }}
                  className={`w-full text-left rounded-2xl border p-4 transition ${
                    isSelected
                      ? 'border-indigo-500 bg-indigo-50/60 dark:bg-indigo-950/30 shadow-sm'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-slate-300 dark:hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Badge variant={catVariant(msg.category)}>{msg.category.replace('_', ' ')}</Badge>
                      <span className="text-[11px] font-medium text-slate-400">P{msg.priority_score}</span>
                    </div>
                    <span className="text-[11px] text-slate-400 shrink-0">
                      {new Date(msg.received_at).toLocaleDateString()}
                    </span>
                  </div>
                  <p
                    className={`mt-2 text-sm truncate ${
                      msg.is_read ? 'font-medium text-slate-700 dark:text-slate-200' : 'font-bold text-slate-900 dark:text-white'
                    }`}
                  >
                    {msg.subject}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
                    {msg.sender_name || msg.sender_email}
                  </p>
                  <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 line-clamp-2">
                    {msg.ai_summary || msg.snippet}
                  </p>
                </button>
              );
            })}

            {/* Pagination Footer */}
            {data.total_pages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-slate-500">
                <span>
                  Page {data.page} of {data.total_pages} ({data.total} emails)
                </span>
                <div className="flex gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={data.page <= 1}
                    icon={<ChevronLeft className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Prev
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={data.page >= data.total_pages}
                    icon={<ChevronRight className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </div>

          {/* Full Conversation & Detail View */}
          <Card className="lg:col-span-3 space-y-4 lg:sticky lg:top-20">
            {!selected ? (
              <EmptyState
                icon={<Inbox className="h-5 w-5" />}
                title="Select an email to inspect"
                description="View the AI summary, priority classification, security scan, complete Gmail conversation thread, and generate a reply."
              />
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={catVariant(selected.category)}>
                        {selected.category === 'SUSPICIOUS' && <ShieldAlert className="h-3 w-3" />}
                        {selected.category.replace('_', ' ')} (Priority {selected.priority_score}/100)
                      </Badge>
                      {selected.is_archived && <Badge variant="neutral">Archived</Badge>}
                    </div>
                    <h3 className="text-base font-bold text-slate-900 dark:text-white">{selected.subject}</h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      From: <strong className="text-slate-700 dark:text-slate-200">{selected.sender_name}</strong> &lt;
                      {selected.sender_email}&gt; • {new Date(selected.received_at).toLocaleString()}
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      icon={
                        <Star className={`h-3.5 w-3.5 ${selected.is_important ? 'fill-amber-400 text-amber-400' : ''}`} />
                      }
                      onClick={() => void handleToggle(selected, { is_important: !selected.is_important })}
                    >
                      {selected.is_important ? 'Important' : 'Mark Important'}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      icon={<Archive className="h-3.5 w-3.5" />}
                      onClick={() => void handleToggle(selected, { is_archived: !selected.is_archived })}
                    >
                      {selected.is_archived ? 'Unarchive' : 'Archive'}
                    </Button>
                    {selected.category !== 'SUSPICIOUS' && (
                      <Button
                        size="sm"
                        icon={<MessageSquareReply className="h-3.5 w-3.5" />}
                        onClick={() => onReplyToMessage(selected)}
                      >
                        Generate Reply
                      </Button>
                    )}
                  </div>
                </div>

                {/* AI Summary Box */}
                <div className="rounded-xl border border-indigo-200/70 dark:border-indigo-900/60 bg-indigo-50/50 dark:bg-indigo-950/30 p-3.5 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    AI Summary & Classification Reason
                  </div>
                  <p className="text-xs text-slate-700 dark:text-slate-200">
                    {selected.ai_summary || 'No AI summary generated yet—click "Classify with Gemini AI" once GEMINI_API_KEY is configured.'}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">{selected.classification_reason}</p>
                </div>

                {/* Complete Conversation Thread */}
                {thread && thread.messages.length > 1 ? (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 dark:text-slate-300">
                        <MessagesSquare className="h-4 w-4 text-indigo-500" />
                        Conversation Thread ({thread.messages.length} messages)
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={loadingThread}
                        onClick={() => void loadThreadForMessage(selected, true)}
                      >
                        Refresh Thread
                      </Button>
                    </div>
                    <div className="space-y-3 max-h-[480px] overflow-y-auto pr-1">
                      {thread.messages.map((m) => (
                        <div
                          key={m.id}
                          className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            <span className="font-semibold text-slate-800 dark:text-slate-200">
                              {m.sender_name || m.sender_email}{' '}
                              <Badge variant={m.direction === 'outbound' ? 'indigo' : 'neutral'}>
                                {m.direction === 'outbound' ? 'Sent' : 'Received'}
                              </Badge>
                            </span>
                            <span className="text-slate-400">{new Date(m.received_at).toLocaleString()}</span>
                          </div>
                          <SafeEmailViewer bodyText={m.body_text} securityFlags={m.security_flags} />
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {selected.thread_id && (
                      <div className="flex justify-end">
                        <Button
                          size="sm"
                          variant="ghost"
                          loading={loadingThread}
                          onClick={() => void loadThreadForMessage(selected, true)}
                        >
                          Load Full Gmail Thread
                        </Button>
                      </div>
                    )}
                    <SafeEmailViewer bodyText={selected.body_text} securityFlags={selected.security_flags} />
                  </div>
                )}
              </>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
