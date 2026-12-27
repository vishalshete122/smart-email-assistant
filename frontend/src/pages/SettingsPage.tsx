import React, { useRef, useState } from 'react';
import {
  Ban,
  CheckCircle2,
  ExternalLink,
  Mail,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { HealthStatus } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';

export const SettingsPage: React.FC<{ health: HealthStatus | null }> = ({ health }) => {
  const { user, refreshUser } = useAuth();
  const { notify } = useToast();
  const { data: accounts, reload: reloadAccounts } = useAsync(() => api.listAccounts(), []);
  const { data: capabilities } = useAsync(() => api.getCapabilities(), []);
  const { data: suppressed, reload: reloadSuppressed } = useAsync(() => api.listSuppressed(), []);
  const { data: logs, reload: reloadLogs } = useAsync(() => api.getAuditLogs(), []);

  const [mockEmail, setMockEmail] = useState('dev.tester@demo.example.com');
  const [connectingMock, setConnectingMock] = useState(false);
  const [connectingGmail, setConnectingGmail] = useState(false);
  const gmailConnectInFlightRef = useRef(false);
  const [verifyingAi, setVerifyingAi] = useState(false);
  const [aiTestMsg, setAiTestMsg] = useState<string | null>(null);
  const [dailyLimit, setDailyLimit] = useState(user?.daily_send_limit ?? 25);
  const [autoFollowup, setAutoFollowup] = useState(user?.auto_followup_send_enabled ?? false);
  const [savingLimits, setSavingLimits] = useState(false);
  const [disconnectId, setDisconnectId] = useState<number | null>(null);

  const [optOutEmail, setOptOutEmail] = useState('');
  const [optOutReason, setOptOutReason] = useState<'opt_out' | 'bounce' | 'manual'>('opt_out');

  const handleTestAi = async () => {
    setVerifyingAi(true);
    setAiTestMsg(null);
    try {
      const res = await api.verifyAi();
      setAiTestMsg(res.message);
      notify('Gemini API Connected', 'success', res.message);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to reach Gemini API';
      setAiTestMsg(msg);
      notify('Gemini Connection Failed', 'error', msg);
    } finally {
      setVerifyingAi(false);
    }
  };

  const handleConnectGmail = async (includeSendScope: boolean, loginHint?: string) => {
    if (gmailConnectInFlightRef.current) return;
    gmailConnectInFlightRef.current = true;
    setConnectingGmail(true);
    try {
      const res = await api.getGmailAuthUrl(includeSendScope, loginHint);
      if (!res.configured || !res.auth_url) {
        notify('Google OAuth Not Configured', 'warning', res.message);
        gmailConnectInFlightRef.current = false;
        setConnectingGmail(false);
        return;
      }
      // Full browser redirect so Google's account chooser & consent screen returns cleanly to the app
      window.location.href = res.auth_url;
    } catch (err) {
      notify('OAuth Error', 'error', err instanceof Error ? err.message : 'Error');
      gmailConnectInFlightRef.current = false;
      setConnectingGmail(false);
    }
  };

  const handleConnectMock = async (e: React.FormEvent) => {
    e.preventDefault();
    setConnectingMock(true);
    try {
      await api.connectMockAccount({
        email_address: mockEmail.trim(),
        display_name: 'Developer Test Mailbox',
        seed_sample_emails: true,
      });
      notify('Developer Mock Mailbox Connected', 'success', 'Sample emails loaded (ALLOW_MOCK_MODE=true).');
      await reloadAccounts();
      await reloadLogs();
    } catch (err) {
      notify('Failed to connect', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setConnectingMock(false);
    }
  };

  const handleDisconnect = async () => {
    if (disconnectId === null) return;
    try {
      const res = await api.disconnectAccount(disconnectId);
      notify('Account Disconnected', 'info', res.message);
      setDisconnectId(null);
      await reloadAccounts();
      await reloadLogs();
    } catch (err) {
      notify('Disconnect Failed', 'error', err instanceof Error ? err.message : 'Error');
      setDisconnectId(null);
    }
  };

  const handleSaveLimits = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingLimits(true);
    try {
      await api.updateSettings({
        daily_send_limit: dailyLimit,
        auto_followup_send_enabled: autoFollowup,
      });
      await refreshUser();
      notify('Guardrail Settings Saved', 'success');
      await reloadLogs();
    } catch (err) {
      notify('Save Failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setSavingLimits(false);
    }
  };

  const handleAddSuppression = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!optOutEmail.trim()) return;
    try {
      await api.registerOptOut({
        email: optOutEmail.trim(),
        reason: optOutReason,
        notes: 'Added in Settings',
      });
      setOptOutEmail('');
      notify('Recipient Added to Suppression List', 'warning');
      await reloadSuppressed();
      await reloadLogs();
    } catch (err) {
      notify('Failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const aiMode = health?.ai_mode || 'unconfigured';

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Real Google Gemini AI Configuration Status */}
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-indigo-500" />
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              Google Gemini AI Provider
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant={aiMode === 'live_gemini' ? 'emerald' : aiMode === 'mock_dev' ? 'amber' : 'rose'}>
              {aiMode === 'live_gemini'
                ? `Gemini Configured (${health?.gemini_model || 'gemini-3.8-flash'})`
                : aiMode === 'mock_dev'
                ? 'Developer Mock AI Mode'
                : 'Not Configured'}
            </Badge>
            <Button size="sm" variant="outline" loading={verifyingAi} onClick={() => void handleTestAi()}>
              Test Gemini Connection
            </Button>
          </div>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {health?.ai_status?.message ||
            'Configure GEMINI_API_KEY and GEMINI_MODEL in backend/.env to enable real AI classification, summarization, reply generation, and cold email drafting. Errors are surfaced transparently without silent fake fallbacks.'}
        </p>
        {aiTestMsg && (
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/50 px-3.5 py-2.5 text-xs text-slate-700 dark:text-slate-200">
            {aiTestMsg}
          </div>
        )}
      </Card>

      {/* Real Gmail OAuth 2.0 Integration */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              Gmail OAuth 2.0 & Email Integrations
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Connect your real personal Gmail account securely through Google's account picker & consent screen. OAuth tokens are encrypted at rest with Fernet and never exposed to the browser.
            </p>
          </div>
          <Badge variant={capabilities?.gmail_oauth_configured ? 'emerald' : 'amber'}>
            {capabilities?.gmail_oauth_configured ? 'Google OAuth Ready' : 'Credentials Needed in backend/.env'}
          </Badge>
        </div>

        {/* Connected Gmail Accounts */}
        {accounts && accounts.length > 0 && (
          <div className="space-y-2.5">
            {accounts.map((acc) => (
              <div
                key={acc.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4"
              >
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="h-5 w-5 text-emerald-500 shrink-0" />
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">{acc.email_address}</p>
                      <Badge variant={acc.has_send_scope ? 'emerald' : 'sky'}>
                        {acc.has_send_scope ? 'Read & Send Granted' : 'Read-Only Granted'}
                      </Badge>
                      {acc.is_mock && <Badge variant="amber">Dev Mock</Badge>}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Provider: {acc.provider} •{' '}
                      {acc.last_synced_at
                        ? `Last synced ${new Date(acc.last_synced_at).toLocaleString()}`
                        : 'Ready to sync'}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {acc.provider === 'gmail' && !acc.is_mock && !acc.has_send_scope && (
                    <Button
                      size="sm"
                      variant="primary"
                      loading={connectingGmail}
                      icon={<Send className="h-3.5 w-3.5" />}
                      onClick={() => void handleConnectGmail(true, acc.email_address)}
                    >
                      Enable Gmail Sending
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={<Trash2 className="h-3.5 w-3.5 text-rose-500" />}
                    onClick={() => setDisconnectId(acc.id)}
                  >
                    Disconnect
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          {/* Primary Gmail OAuth Card */}
          <div className="rounded-xl border border-indigo-200/80 dark:border-indigo-900/60 bg-indigo-50/30 dark:bg-indigo-950/20 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-slate-900 dark:text-white">
                Connect Personal Gmail (OAuth 2.0)
              </span>
              <Badge variant="indigo">Minimum Scopes</Badge>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
              Starts with read-only permission (<code className="text-[11px]">gmail.readonly</code>) to sync and classify your inbox. Sending permission (<code className="text-[11px]">gmail.send</code>) is requested separately only when you choose to enable sending. We never ask for your Gmail password.
            </p>
            <div className="rounded-lg bg-white/80 dark:bg-slate-900/80 border border-slate-200 dark:border-slate-800 px-3 py-2 text-[11px] text-slate-500">
              Authorized Redirect URI:{' '}
              <code className="font-mono text-slate-800 dark:text-slate-200 break-all">
                {capabilities?.google_redirect_uri || 'http://localhost:8000/api/accounts/gmail/callback'}
              </code>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                loading={connectingGmail}
                icon={<ExternalLink className="h-3.5 w-3.5" />}
                onClick={() => void handleConnectGmail(false)}
              >
                Connect Gmail Account (Read-Only)
              </Button>
              <Button
                size="sm"
                variant="outline"
                loading={connectingGmail}
                icon={<Send className="h-3.5 w-3.5" />}
                onClick={() => void handleConnectGmail(true)}
              >
                Connect with Send Permission
              </Button>
            </div>
          </div>

          {/* Microsoft Graph Architecture Card */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-slate-900 dark:text-white">Microsoft Graph (Outlook)</span>
              <Badge variant="sky">Architecture Ready</Badge>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Provider interface and Azure AD OAuth hooks are ready in{' '}
              <code className="text-[11px]">email_provider.py</code> for future Outlook / Microsoft 365 support.
            </p>
            <p className="text-[11px] text-slate-400">
              Status: {capabilities?.microsoft_graph_status || 'architecture_ready_credentials_not_configured'}
            </p>
          </div>
        </div>

        {/* Developer-Only Mock Mailbox (hidden in normal production mode!) */}
        {capabilities?.mock_mode_available && (
          <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/40 dark:bg-amber-950/20 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-slate-900 dark:text-white">
                Developer Testing Mock Mailbox
              </span>
              <Badge variant="amber">ALLOW_MOCK_MODE=true</Badge>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              Visible only because developer mock mode is explicitly enabled. Simulates inbox messages locally without touching Gmail.
            </p>
            <form onSubmit={handleConnectMock} className="flex flex-wrap gap-2">
              <input
                type="email"
                className="input-field py-2 text-xs flex-1 min-w-[200px]"
                value={mockEmail}
                onChange={(e) => setMockEmail(e.target.value)}
                required
              />
              <Button size="sm" type="submit" variant="outline" loading={connectingMock} icon={<Mail className="h-3.5 w-3.5" />}>
                Connect Dev Mock Mailbox
              </Button>
            </form>
          </div>
        )}
      </Card>

      {/* Guardrails & Opt-out Suppression */}
      <div className="grid gap-6 md:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-500" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Sending Limits & Follow-up Permissions
            </h3>
          </div>
          <form onSubmit={handleSaveLimits} className="space-y-4">
            <div>
              <label className="label-text">Daily Outreach Send Cap (1–200)</label>
              <input
                type="number"
                min={1}
                max={200}
                className="input-field"
                value={dailyLimit}
                onChange={(e) => setDailyLimit(Number(e.target.value) || 25)}
              />
            </div>
            <label className="flex items-start gap-2.5 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={autoFollowup}
                onChange={(e) => setAutoFollowup(e.target.checked)}
              />
              <span>
                Allow user-permitted follow-ups to send without manual re-approval (off by default—recommended to keep off).
              </span>
            </label>
            <Button size="sm" type="submit" loading={savingLimits}>
              Save Safeguards
            </Button>
          </form>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Ban className="h-5 w-5 text-rose-500" />
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Opt-Out & Bounce Suppression List
            </h3>
          </div>
          <form onSubmit={handleAddSuppression} className="flex gap-2">
            <input
              type="email"
              required
              className="input-field py-2 text-xs"
              placeholder="recipient@company.com"
              value={optOutEmail}
              onChange={(e) => setOptOutEmail(e.target.value)}
            />
            <select
              className="input-field w-28 py-2 text-xs"
              value={optOutReason}
              onChange={(e) => setOptOutReason(e.target.value as 'opt_out' | 'bounce' | 'manual')}
            >
              <option value="opt_out">Opt-out</option>
              <option value="bounce">Bounce</option>
              <option value="manual">Manual</option>
            </select>
            <Button size="sm" type="submit">
              Block
            </Button>
          </form>
          <div className="max-h-40 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 text-xs">
            {!suppressed || suppressed.length === 0 ? (
              <p className="text-slate-400">No suppressed recipients yet.</p>
            ) : (
              suppressed.map((s) => (
                <div key={s.id} className="flex items-center justify-between py-2">
                  <span className="font-mono text-slate-700 dark:text-slate-300">{s.email}</span>
                  <Badge variant="rose">{s.reason}</Badge>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Audit Trail */}
      <Card>
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
          Recent Security & Action Audit Logs
        </h3>
        <div className="max-h-60 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 text-xs">
          {!logs || logs.length === 0 ? (
            <p className="text-slate-400">No audit logs recorded yet.</p>
          ) : (
            logs.map((l) => (
              <div key={l.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="flex items-center gap-2">
                  <Badge variant={l.status === 'success' ? 'emerald' : 'rose'}>{l.status}</Badge>
                  <span className="font-mono font-medium text-slate-800 dark:text-slate-200">{l.action}</span>
                  <span className="text-slate-400">({l.resource_type})</span>
                </div>
                <span className="text-slate-400">{new Date(l.created_at).toLocaleString()}</span>
              </div>
            ))
          )}
        </div>
      </Card>

      <ConfirmDialog
        open={disconnectId !== null}
        title="Disconnect Email Account?"
        description="This will deactivate the account, attempt to revoke its OAuth token with Google, and permanently wipe stored encrypted tokens."
        confirmLabel="Disconnect & Revoke"
        variant="danger"
        onConfirm={() => void handleDisconnect()}
        onCancel={() => setDisconnectId(null)}
      />
    </div>
  );
};
