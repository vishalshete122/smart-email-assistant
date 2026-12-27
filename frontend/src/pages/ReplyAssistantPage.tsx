import React, { useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Maximize2,
  Minimize2,
  RefreshCw,
  Send,
  Sparkles,
  Wand2,
} from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { EmailTone, InboxMessage, ReplyDraft } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/EmptyState';

const TONES: EmailTone[] = ['professional', 'friendly', 'formal', 'concise', 'detailed'];

export const ReplyAssistantPage: React.FC<{
  targetMessage: InboxMessage | null;
  onClearTarget: () => void;
}> = ({ targetMessage, onClearTarget }) => {
  const { notify } = useToast();
  const { data: drafts, reload } = useAsync(() => api.listReplyDrafts(), []);

  const [inboxMessageId, setInboxMessageId] = useState<number | undefined>(undefined);
  const [recipientEmail, setRecipientEmail] = useState('');
  const [originalSubject, setOriginalSubject] = useState('');
  const [originalBody, setOriginalBody] = useState('');
  const [userHint, setUserHint] = useState('');
  const [tone, setTone] = useState<EmailTone>('professional');
  const [generating, setGenerating] = useState(false);

  const [activeDraft, setActiveDraft] = useState<ReplyDraft | null>(null);
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [improving, setImproving] = useState(false);
  const [confirmSend, setConfirmSend] = useState(false);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (targetMessage) {
      setInboxMessageId(targetMessage.id);
      setRecipientEmail(targetMessage.sender_email);
      setOriginalSubject(targetMessage.subject);
      setOriginalBody(targetMessage.body_text);
      setUserHint('');
      onClearTarget();
    }
  }, [targetMessage, onClearTarget]);

  const loadDraft = (d: ReplyDraft) => {
    setActiveDraft(d);
    setEditSubject(d.subject);
    setEditBody(d.body);
    setTone(d.tone);
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!recipientEmail.trim() && !inboxMessageId) {
      notify('Recipient required', 'warning', 'Select an email from Smart Inbox or enter a recipient email address.');
      return;
    }
    if (!userHint.trim()) {
      notify('Hint required', 'warning', 'Enter a short natural-language hint for your reply.');
      return;
    }
    setGenerating(true);
    try {
      const created = await api.generateReply({
        inbox_message_id: inboxMessageId,
        recipient_email: recipientEmail.trim() || undefined,
        original_subject: originalSubject.trim(),
        original_body: originalBody.trim(),
        user_hint: userHint.trim(),
        tone,
      });
      loadDraft(created);
      notify('Reply draft generated', 'success', 'Edit freely and click Approve before sending.');
      await reload();
    } catch (err) {
      notify('Generation failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setGenerating(false);
    }
  };

  const handleImprove = async (action: 'grammar' | 'rewrite' | 'shorten' | 'expand' | 'regenerate') => {
    if (!activeDraft) return;
    setImproving(true);
    try {
      const updated = await api.improveReply({
        draft_id: activeDraft.id,
        action,
        tone,
      });
      loadDraft(updated);
      notify('Draft updated', 'info', `Applied '${action}' in ${tone} tone.`);
      await reload();
    } catch (err) {
      notify('Update failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setImproving(false);
    }
  };

  const handleSave = async () => {
    if (!activeDraft) return;
    try {
      const updated = await api.updateReplyDraft(activeDraft.id, {
        subject: editSubject,
        body: editBody,
        tone,
      });
      loadDraft(updated);
      notify('Draft saved', 'success');
      await reload();
    } catch (err) {
      notify('Save failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleApprove = async () => {
    if (!activeDraft) return;
    try {
      // Save any edits first if changed
      if (editSubject !== activeDraft.subject || editBody !== activeDraft.body) {
        await api.updateReplyDraft(activeDraft.id, { subject: editSubject, body: editBody, tone });
      }
      const approved = await api.approveReply(activeDraft.id);
      loadDraft(approved);
      notify('Reply approved', 'success', 'Ready to send when you confirm.');
      await reload();
    } catch (err) {
      notify('Approval failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleSend = async () => {
    if (!activeDraft) return;
    setSending(true);
    try {
      const sent = await api.sendReply(activeDraft.id);
      loadDraft(sent);
      setConfirmSend(false);
      notify('Reply sent', 'success', `Dispatched via ${sent.delivery_mode}.`);
      await reload();
    } catch (err) {
      notify('Send failed', 'error', err instanceof Error ? err.message : 'Error');
      setConfirmSend(false);
    } finally {
      setSending(false);
    }
  };

  const handleCopy = async () => {
    if (!editBody) return;
    try {
      await navigator.clipboard.writeText(`Subject: ${editSubject}\n\n${editBody}`);
      notify('Copied to clipboard', 'success');
    } catch {
      notify('Copy unavailable', 'warning', 'Select and copy the text manually.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-5">
        {/* Incoming Context + User Hint */}
        <Card className="xl:col-span-2 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              AI Professional Reply Generator
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Give a short hint—AI drafts a polished response without inventing commitments, prices, or deadlines.
            </p>
          </div>

          <form onSubmit={handleGenerate} className="space-y-3.5">
            <div>
              <label className="label-text">Recipient Email *</label>
              <input
                type="email"
                required={!inboxMessageId}
                className="input-field"
                placeholder="recipient@company.com"
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Incoming Email Subject</label>
              <input
                className="input-field"
                placeholder="Subject of the email you are replying to"
                value={originalSubject}
                onChange={(e) => setOriginalSubject(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Incoming Email Context</label>
              <textarea
                className="input-field min-h-[100px]"
                placeholder="Paste the email you are replying to..."
                value={originalBody}
                onChange={(e) => setOriginalBody(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Your Short Reply Hint *</label>
              <textarea
                className="input-field min-h-[76px]"
                required
                placeholder="e.g. I need until Monday. Politely explain."
                value={userHint}
                onChange={(e) => setUserHint(e.target.value)}
              />
            </div>

            <div>
              <label className="label-text">Tone</label>
              <div className="flex flex-wrap gap-1.5">
                {TONES.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setTone(t)}
                    className={`rounded-xl px-3 py-1.5 text-xs font-medium capitalize transition ${
                      tone === t
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            </div>

            <Button type="submit" loading={generating} className="w-full" icon={<Sparkles className="h-4 w-4" />}>
              Generate Reply Draft
            </Button>
          </form>
        </Card>

        {/* Editable Output & Refine Toolbar */}
        <Card className="xl:col-span-3 space-y-4">
          {!activeDraft ? (
            <EmptyState
              icon={<Wand2 className="h-6 w-6" />}
              title="Editable AI Reply Workspace"
              description="Generate a reply from your hint to unlock tone controls, grammar polish, shorten/expand tools, and approval-gated sending."
            />
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900 dark:text-white">
                    To: {activeDraft.recipient_email}
                  </span>
                  <Badge
                    variant={
                      activeDraft.status === 'sent'
                        ? 'emerald'
                        : activeDraft.status === 'approved'
                        ? 'sky'
                        : 'amber'
                    }
                  >
                    {activeDraft.status}
                  </Badge>
                </div>
                <Button size="sm" variant="outline" icon={<Copy className="h-3.5 w-3.5" />} onClick={() => void handleCopy()}>
                  Copy Reply
                </Button>
              </div>

              {activeDraft.status !== 'sent' && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" loading={improving} onClick={() => void handleImprove('grammar')}>
                    Grammar Fix
                  </Button>
                  <Button size="sm" variant="outline" loading={improving} onClick={() => void handleImprove('rewrite')}>
                    Rewrite ({tone})
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    loading={improving}
                    icon={<Minimize2 className="h-3.5 w-3.5" />}
                    onClick={() => void handleImprove('shorten')}
                  >
                    Shorten
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    loading={improving}
                    icon={<Maximize2 className="h-3.5 w-3.5" />}
                    onClick={() => void handleImprove('expand')}
                  >
                    Expand
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    loading={improving}
                    icon={<RefreshCw className="h-3.5 w-3.5" />}
                    onClick={() => void handleImprove('regenerate')}
                  >
                    Regenerate
                  </Button>
                </div>
              )}

              <div>
                <label className="label-text">Subject</label>
                <input
                  className="input-field"
                  disabled={activeDraft.status === 'sent'}
                  value={editSubject}
                  onChange={(e) => setEditSubject(e.target.value)}
                />
              </div>
              <div>
                <label className="label-text">Reply Body (Editable)</label>
                <textarea
                  className="input-field min-h-[230px] leading-relaxed"
                  disabled={activeDraft.status === 'sent'}
                  value={editBody}
                  onChange={(e) => setEditBody(e.target.value)}
                />
              </div>

              {activeDraft.status !== 'sent' ? (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
                  <Button size="sm" variant="outline" onClick={() => void handleSave()}>
                    Save Draft
                  </Button>
                  <div className="flex gap-2">
                    <Button size="sm" variant="success" icon={<Check className="h-3.5 w-3.5" />} onClick={() => void handleApprove()}>
                      Approve Reply
                    </Button>
                    <Button
                      size="sm"
                      disabled={!activeDraft.approved_by_user}
                      icon={<Send className="h-3.5 w-3.5" />}
                      onClick={() => setConfirmSend(true)}
                    >
                      Send Reply
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-3 text-xs text-emerald-800 dark:text-emerald-200">
                  Sent via <strong>{activeDraft.delivery_mode}</strong> on{' '}
                  {activeDraft.sent_at ? new Date(activeDraft.sent_at).toLocaleString() : ''}.
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      {/* Recent Reply Drafts */}
      {drafts && drafts.length > 0 && (
        <Card>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
            Saved Reply Drafts ({drafts.length})
          </h3>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {drafts.map((d) => (
              <button
                key={d.id}
                onClick={() => loadDraft(d)}
                className="flex w-full items-center justify-between gap-3 py-2.5 px-2 text-left hover:bg-slate-50 dark:hover:bg-slate-800/40 rounded-xl transition"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 dark:text-white truncate">{d.subject}</p>
                  <p className="text-xs text-slate-500 truncate">
                    To {d.recipient_email} • Hint: "{d.user_hint}"
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="neutral">{d.tone}</Badge>
                  <Badge variant={d.status === 'sent' ? 'emerald' : d.status === 'approved' ? 'sky' : 'amber'}>
                    {d.status}
                  </Badge>
                </div>
              </button>
            ))}
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={confirmSend}
        title="Confirm Reply Send"
        description={`Send your approved reply to ${activeDraft?.recipient_email} now?`}
        confirmLabel="Send Reply"
        loading={sending}
        onConfirm={() => void handleSend()}
        onCancel={() => setConfirmSend(false)}
      />
    </div>
  );
};
