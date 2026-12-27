import React, { useState } from 'react';
import {
  Check,
  Clock,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { FollowUp } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/EmptyState';

export const FollowUpsPage: React.FC = () => {
  const { notify } = useToast();
  const { data: followups, loading, reload } = useAsync(() => api.listFollowUps(), []);
  const [showCreate, setShowCreate] = useState(false);
  const [recipientName, setRecipientName] = useState('');
  const [recipientEmail, setRecipientEmail] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [originalSubject, setOriginalSubject] = useState('');
  const [intervalDays, setIntervalDays] = useState(3);
  const [creating, setCreating] = useState(false);
  const [checkingReplies, setCheckingReplies] = useState(false);
  const [confirmTarget, setConfirmTarget] = useState<FollowUp | null>(null);
  const [sending, setSending] = useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await api.createFollowUp({
        recipient_name: recipientName.trim(),
        recipient_email: recipientEmail.trim(),
        company_name: companyName.trim(),
        original_subject: originalSubject.trim(),
        interval_days: intervalDays,
        auto_send_permitted: false,
      });
      notify('Follow-up scheduled', 'success', 'AI drafted a polite follow-up awaiting your approval.');
      setRecipientName('');
      setRecipientEmail('');
      setCompanyName('');
      setOriginalSubject('');
      setShowCreate(false);
      await reload();
    } catch (err) {
      notify('Unable to schedule', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setCreating(false);
    }
  };

  const handleCheckReplies = async () => {
    setCheckingReplies(true);
    try {
      const res = await api.checkFollowUpReplies();
      notify(
        'Reply detection complete',
        'info',
        `Checked ${res.checked} item(s): ${res.cancelled_by_reply} cancelled (reply received), ${res.suppressed} suppressed, ${res.overdue} overdue.`
      );
      await reload();
    } catch (err) {
      notify('Check failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setCheckingReplies(false);
    }
  };

  const handleApprove = async (fu: FollowUp) => {
    try {
      await api.updateFollowUp(fu.id, { approve: true });
      notify('Follow-up approved', 'success');
      await reload();
    } catch (err) {
      notify('Approve failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleRegenerate = async (fu: FollowUp) => {
    try {
      await api.suggestFollowUp(fu.id);
      notify('Follow-up draft refreshed', 'info');
      await reload();
    } catch (err) {
      notify('Refresh failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleCancel = async (fu: FollowUp) => {
    try {
      await api.cancelFollowUp(fu.id);
      notify('Follow-up cancelled', 'warning');
      await reload();
    } catch (err) {
      notify('Cancel failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleSend = async () => {
    if (!confirmTarget) return;
    setSending(true);
    try {
      await api.sendFollowUp(confirmTarget.id);
      notify('Follow-up sent', 'success', `Sent to ${confirmTarget.recipient_email}`);
      setConfirmTarget(null);
      await reload();
    } catch (err) {
      notify('Send blocked', 'error', err instanceof Error ? err.message : 'Error');
      setConfirmTarget(null);
    } finally {
      setSending(false);
    }
  };

  const statusBadge = (status: FollowUp['status']) => {
    if (status === 'sent') return 'emerald' as const;
    if (status === 'approved') return 'sky' as const;
    if (status === 'overdue' || status === 'suppressed') return 'rose' as const;
    if (status === 'cancelled_reply_received') return 'indigo' as const;
    return 'amber' as const;
  };

  return (
    <div className="space-y-6">
      <Card className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Follow-up & Conversation Tracking Agent
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Tracks pending outreach, cancels automatically when a reply arrives, suppresses opt-outs/bounces, and never sends without approval.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            loading={checkingReplies}
            icon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void handleCheckReplies()}
          >
            Check Replies & Overdue
          </Button>
          <Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setShowCreate((v) => !v)}>
            Schedule Follow-up
          </Button>
        </div>
      </Card>

      {showCreate && (
        <Card className="border-indigo-200 dark:border-indigo-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
            Track New Conversation Follow-up
          </h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <input className="input-field" placeholder="Recipient Name" value={recipientName} onChange={(e) => setRecipientName(e.target.value)} />
            <input className="input-field" type="email" required placeholder="Recipient Email *" value={recipientEmail} onChange={(e) => setRecipientEmail(e.target.value)} />
            <input className="input-field" placeholder="Company Name" value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
            <input className="input-field" required placeholder="Original Subject *" value={originalSubject} onChange={(e) => setOriginalSubject(e.target.value)} />
            <div className="flex gap-2">
              <input
                type="number"
                min={1}
                max={30}
                className="input-field w-20"
                value={intervalDays}
                onChange={(e) => setIntervalDays(Number(e.target.value) || 3)}
                title="Follow-up interval in days"
              />
              <Button type="submit" loading={creating} className="flex-1">
                Create
              </Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? (
        <p className="text-xs text-slate-400">Loading follow-ups...</p>
      ) : !followups || followups.length === 0 ? (
        <EmptyState
          icon={<Clock className="h-6 w-6" />}
          title="No follow-ups tracked yet"
          description="Send an approved outreach email with follow-up tracking enabled, or schedule one manually above."
        />
      ) : (
        <div className="grid gap-4">
          {followups.map((fu) => (
            <Card key={fu.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                      {fu.original_subject}
                    </h3>
                    <Badge variant={statusBadge(fu.status)}>{fu.status.replace(/_/g, ' ')}</Badge>
                    {fu.is_overdue && <Badge variant="rose">Overdue</Badge>}
                    {fu.is_demo && <Badge variant="amber">Sample</Badge>}
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    To: {fu.recipient_name ? `${fu.recipient_name} ` : ''}&lt;{fu.recipient_email}&gt;
                    {fu.company_name ? ` (${fu.company_name})` : ''} • Interval: {fu.interval_days}d • Due:{' '}
                    {new Date(fu.due_at).toLocaleString()}
                  </p>
                  {fu.cancellation_reason && (
                    <p className="mt-1 text-xs font-medium text-indigo-600 dark:text-indigo-400">
                      Note: {fu.cancellation_reason}
                    </p>
                  )}
                </div>

                {['pending', 'overdue', 'approved'].includes(fu.status) && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      icon={<Sparkles className="h-3.5 w-3.5" />}
                      onClick={() => void handleRegenerate(fu)}
                    >
                      Refresh Draft
                    </Button>
                    {!fu.approved_by_user && (
                      <Button
                        size="sm"
                        variant="success"
                        icon={<Check className="h-3.5 w-3.5" />}
                        onClick={() => void handleApprove(fu)}
                      >
                        Approve
                      </Button>
                    )}
                    <Button
                      size="sm"
                      disabled={!fu.approved_by_user}
                      icon={<Send className="h-3.5 w-3.5" />}
                      onClick={() => setConfirmTarget(fu)}
                    >
                      Send
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={<XCircle className="h-3.5 w-3.5 text-rose-500" />}
                      onClick={() => void handleCancel(fu)}
                    >
                      Cancel
                    </Button>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-3.5 text-xs space-y-1">
                <p className="font-semibold text-slate-700 dark:text-slate-200">
                  Suggested Follow-up — {fu.suggested_subject}
                </p>
                <p className="whitespace-pre-wrap text-slate-600 dark:text-slate-300 leading-relaxed">
                  {fu.suggested_body}
                </p>
              </div>
            </Card>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirmTarget)}
        title="Confirm Follow-up Send"
        description={`Dispatch approved follow-up to ${confirmTarget?.recipient_email}?`}
        confirmLabel="Send Follow-up"
        loading={sending}
        onConfirm={() => void handleSend()}
        onCancel={() => setConfirmTarget(null)}
      />
    </div>
  );
};
