import React, { useEffect, useState } from 'react';
import {
  Check,
  Edit3,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { Contact, EmailTone, OutreachEmail, OutreachObjective } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/EmptyState';

export const OutreachPage: React.FC<{
  preselectedContact: Contact | null;
  onClearPreselected: () => void;
}> = ({ preselectedContact, onClearPreselected }) => {
  const { notify } = useToast();
  const { data: campaigns, loading, reload } = useAsync(() => api.listCampaigns(), []);
  const [objective, setObjective] = useState<OutreachObjective>('job_opportunity');
  const [companyName, setCompanyName] = useState('');
  const [companyIndustry, setCompanyIndustry] = useState('');
  const [recipientName, setRecipientName] = useState('');
  const [recipientRole, setRecipientRole] = useState('Hiring Manager');
  const [recipientEmail, setRecipientEmail] = useState('');
  const [opportunityContext, setOpportunityContext] = useState('');
  const [tone, setTone] = useState<EmailTone>('professional');
  const [customNotes, setCustomNotes] = useState('');
  const [contactId, setContactId] = useState<number | undefined>(undefined);
  const [generating, setGenerating] = useState(false);

  // Active preview & editor
  const [selectedEmail, setSelectedEmail] = useState<OutreachEmail | null>(null);
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [savingDraft, setSavingDraft] = useState(false);
  const [confirmSendOpen, setConfirmSendOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [createFollowup, setCreateFollowup] = useState(true);
  const [followupDays, setFollowupDays] = useState(3);

  useEffect(() => {
    if (preselectedContact) {
      setContactId(preselectedContact.id);
      setCompanyName(preselectedContact.company_name);
      setCompanyIndustry(preselectedContact.company_industry);
      setRecipientName(preselectedContact.full_name || '');
      setRecipientRole(preselectedContact.role || 'Hiring Team');
      setRecipientEmail(preselectedContact.email || '');
      onClearPreselected();
    }
  }, [preselectedContact, onClearPreselected]);

  const selectForPreview = (email: OutreachEmail) => {
    setSelectedEmail(email);
    setEditSubject(email.subject);
    setEditBody(email.body);
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!recipientEmail.trim()) {
      notify('Email required', 'warning', 'Provide an authorized recipient email address.');
      return;
    }
    setGenerating(true);
    try {
      const created = await api.generateOutreach({
        objective,
        contact_id: contactId,
        company_name: companyName.trim(),
        company_industry: companyIndustry.trim(),
        recipient_name: recipientName.trim(),
        recipient_role: recipientRole.trim(),
        recipient_email: recipientEmail.trim(),
        opportunity_context: opportunityContext.trim(),
        tone,
        custom_notes: customNotes.trim(),
      });
      selectForPreview(created);
      notify('Personalized draft created', 'success', 'Review, edit, and explicitly approve before sending.');
      await reload();
    } catch (err) {
      notify('Generation failed', 'error', err instanceof Error ? err.message : 'Unable to generate');
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveEdit = async () => {
    if (!selectedEmail) return;
    setSavingDraft(true);
    try {
      const updated = await api.updateOutreachEmail(selectedEmail.id, {
        subject: editSubject,
        body: editBody,
      });
      selectForPreview(updated);
      notify('Draft saved', 'success', 'Edits saved. Remember to approve before sending.');
      await reload();
    } catch (err) {
      notify('Save failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setSavingDraft(false);
    }
  };

  const handleApproveOrReject = async (action: 'approve' | 'reject') => {
    if (!selectedEmail) return;
    try {
      const updated = await api.approveOutreach(selectedEmail.id, action);
      selectForPreview(updated);
      notify(
        action === 'approve' ? 'Draft approved' : 'Draft rejected',
        action === 'approve' ? 'success' : 'warning'
      );
      await reload();
    } catch (err) {
      notify('Action failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleSend = async () => {
    if (!selectedEmail) return;
    setSending(true);
    try {
      const sent = await api.sendOutreach({
        outreach_email_id: selectedEmail.id,
        create_followup: createFollowup,
        followup_interval_days: followupDays,
      });
      selectForPreview(sent);
      setConfirmSendOpen(false);
      notify(
        'Email dispatched',
        'success',
        `Delivered via ${sent.delivery_mode}${createFollowup ? ` & follow-up scheduled in ${followupDays}d` : ''}.`
      );
      await reload();
    } catch (err) {
      notify('Send blocked', 'error', err instanceof Error ? err.message : 'Error');
      setConfirmSendOpen(false);
    } finally {
      setSending(false);
    }
  };

  const allEmails = (campaigns || []).flatMap((c) => c.emails);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-5">
        {/* Composer Form */}
        <Card className="xl:col-span-2 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              AI Cold Email Outreach Agent
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Personalizes outreach using your saved profile and company context. Sending always requires explicit approval.
            </p>
          </div>

          <form onSubmit={handleGenerate} className="space-y-3.5">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label-text">Objective</label>
                <select
                  className="input-field"
                  value={objective}
                  onChange={(e) => setObjective(e.target.value as OutreachObjective)}
                >
                  <option value="job_opportunity">Job Opportunity</option>
                  <option value="internship">Internship</option>
                  <option value="freelance_project">Freelance Project</option>
                  <option value="client_acquisition">Client Acquisition</option>
                  <option value="business_collaboration">Business Collaboration</option>
                </select>
              </div>
              <div>
                <label className="label-text">Tone</label>
                <select
                  className="input-field"
                  value={tone}
                  onChange={(e) => setTone(e.target.value as EmailTone)}
                >
                  <option value="professional">Professional</option>
                  <option value="friendly">Friendly</option>
                  <option value="formal">Formal</option>
                  <option value="concise">Concise</option>
                  <option value="detailed">Detailed</option>
                </select>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label-text">Company Name</label>
                <input
                  className="input-field"
                  placeholder="Target company name"
                  required
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                />
              </div>
              <div>
                <label className="label-text">Industry</label>
                <input
                  className="input-field"
                  placeholder="SaaS, FinTech..."
                  value={companyIndustry}
                  onChange={(e) => setCompanyIndustry(e.target.value)}
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label-text">Contact Name</label>
                <input
                  className="input-field"
                  placeholder="Elena Rostova"
                  value={recipientName}
                  onChange={(e) => setRecipientName(e.target.value)}
                />
              </div>
              <div>
                <label className="label-text">Role</label>
                <input
                  className="input-field"
                  placeholder="Engineering Manager"
                  value={recipientRole}
                  onChange={(e) => setRecipientRole(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="label-text">Authorized Recipient Email *</label>
              <input
                type="email"
                required
                className="input-field"
                placeholder="careers@company.com"
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
              />
            </div>

            <div>
              <label className="label-text">Opportunity Context</label>
              <textarea
                className="input-field min-h-[68px]"
                placeholder="Open role, product launch, or collaboration note..."
                value={opportunityContext}
                onChange={(e) => setOpportunityContext(e.target.value)}
              />
            </div>

            <div>
              <label className="label-text">Extra Notes (Optional)</label>
              <input
                className="input-field"
                placeholder="Highlight a specific project or portfolio link..."
                value={customNotes}
                onChange={(e) => setCustomNotes(e.target.value)}
              />
            </div>

            <Button type="submit" loading={generating} className="w-full" icon={<Sparkles className="h-4 w-4" />}>
              Generate Personalized Email
            </Button>
          </form>
        </Card>

        {/* Preview, Edit, Approve & Send Pane */}
        <Card className="xl:col-span-3 flex flex-col justify-between space-y-4">
          {!selectedEmail ? (
            <EmptyState
              icon={<Edit3 className="h-6 w-6" />}
              title="Email Preview & Approval Workspace"
              description="Generate a new cold email or select a draft from your campaign history below to edit, approve, and send."
            />
          ) : (
            <>
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200 dark:border-slate-800">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                        To: {selectedEmail.recipient_email}
                      </h3>
                      <Badge
                        variant={
                          selectedEmail.status === 'sent'
                            ? 'emerald'
                            : selectedEmail.status === 'approved'
                            ? 'sky'
                            : selectedEmail.status === 'rejected'
                            ? 'rose'
                            : 'amber'
                        }
                      >
                        {selectedEmail.status}
                      </Badge>
                      {selectedEmail.is_demo && <Badge variant="amber">Sample</Badge>}
                    </div>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      {selectedEmail.personalization_notes}
                    </p>
                  </div>
                  <Badge variant="neutral">AI: {selectedEmail.ai_provider_used}</Badge>
                </div>

                <div>
                  <label className="label-text">Subject</label>
                  <input
                    className="input-field"
                    value={editSubject}
                    disabled={selectedEmail.status === 'sent'}
                    onChange={(e) => setEditSubject(e.target.value)}
                  />
                </div>

                <div>
                  <label className="label-text">Email Body (Editable)</label>
                  <textarea
                    className="input-field min-h-[240px] font-sans leading-relaxed"
                    value={editBody}
                    disabled={selectedEmail.status === 'sent'}
                    onChange={(e) => setEditBody(e.target.value)}
                  />
                </div>

                {selectedEmail.status !== 'sent' && (
                  <div className="flex flex-wrap items-center gap-4 rounded-xl bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs">
                    <label className="inline-flex items-center gap-2 text-slate-700 dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={createFollowup}
                        onChange={(e) => setCreateFollowup(e.target.checked)}
                      />
                      Track follow-up after sending
                    </label>
                    {createFollowup && (
                      <div className="flex items-center gap-1.5">
                        <span className="text-slate-500">Interval:</span>
                        <input
                          type="number"
                          min={1}
                          max={30}
                          className="w-16 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-xs"
                          value={followupDays}
                          onChange={(e) => setFollowupDays(Number(e.target.value) || 3)}
                        />
                        <span className="text-slate-500">days</span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {selectedEmail.status !== 'sent' ? (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" loading={savingDraft} onClick={() => void handleSaveEdit()}>
                      Save Draft
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      icon={<RefreshCw className="h-3.5 w-3.5" />}
                      onClick={(e) => {
                        setCompanyName(selectedEmail.company_name);
                        setRecipientName(selectedEmail.recipient_name);
                        setRecipientEmail(selectedEmail.recipient_email);
                        void handleGenerate(e as unknown as React.FormEvent);
                      }}
                    >
                      Regenerate
                    </Button>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="danger"
                      icon={<X className="h-3.5 w-3.5" />}
                      onClick={() => void handleApproveOrReject('reject')}
                    >
                      Reject
                    </Button>
                    <Button
                      size="sm"
                      variant="success"
                      icon={<Check className="h-3.5 w-3.5" />}
                      onClick={() => void handleApproveOrReject('approve')}
                    >
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      disabled={!selectedEmail.approved_by_user}
                      icon={<Send className="h-3.5 w-3.5" />}
                      onClick={() => setConfirmSendOpen(true)}
                      title={
                        selectedEmail.approved_by_user
                          ? 'Send approved email'
                          : 'You must click Approve first'
                      }
                    >
                      Send Approved Email
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-800 dark:text-emerald-200">
                  Sent via <strong>{selectedEmail.delivery_mode}</strong> at{' '}
                  {selectedEmail.sent_at ? new Date(selectedEmail.sent_at).toLocaleString() : ''}. Message ID:{' '}
                  <span className="font-mono">{selectedEmail.provider_message_id}</span>
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      {/* Campaign History */}
      <Card>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">
            Outreach Drafts & Sending History ({allEmails.length})
          </h3>
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <ShieldAlert className="h-4 w-4 text-indigo-500" />
            Duplicate guard, opt-out check & daily cap enforced automatically
          </div>
        </div>
        {loading ? (
          <p className="text-xs text-slate-400">Loading campaigns...</p>
        ) : allEmails.length === 0 ? (
          <p className="text-xs text-slate-500">No outreach emails generated yet.</p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {allEmails.map((item) => (
              <button
                key={item.id}
                onClick={() => selectForPreview(item)}
                className={`flex w-full flex-wrap items-center justify-between gap-3 py-3 px-2.5 text-left rounded-xl transition ${
                  selectedEmail?.id === item.id
                    ? 'bg-indigo-50/70 dark:bg-indigo-950/40'
                    : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                }`}
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 dark:text-white truncate">{item.subject}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                    {item.company_name} • {item.recipient_email}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {item.is_demo && <Badge variant="amber">Sample</Badge>}
                  <Badge
                    variant={
                      item.status === 'sent'
                        ? 'emerald'
                        : item.status === 'approved'
                        ? 'sky'
                        : item.status === 'rejected'
                        ? 'rose'
                        : 'amber'
                    }
                  >
                    {item.status}
                  </Badge>
                </div>
              </button>
            ))}
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={confirmSendOpen}
        title="Confirm Email Delivery"
        description={`You have approved this outreach email to ${selectedEmail?.recipient_email}. Dispatch it now through your connected email account?`}
        confirmLabel="Send Email"
        variant="primary"
        loading={sending}
        onConfirm={() => void handleSend()}
        onCancel={() => setConfirmSendOpen(false)}
      />
    </div>
  );
};
