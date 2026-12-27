import type {
  AgentRunResult,
  AnalyticsData,
  AuditLog,
  AuthResponse,
  Campaign,
  CompanyWithContacts,
  Contact,
  DashboardStats,
  EmailAccount,
  EmailTone,
  FollowUp,
  GmailAuthUrl,
  HealthStatus,
  InboxListResponse,
  InboxMessage,
  InboxSyncResponse,
  OutreachEmail,
  OutreachObjective,
  ProviderCapabilities,
  ReplyDraft,
  SuppressedRecipient,
  ThreadConversation,
  User,
  UserProfile,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const TOKEN_KEY = 'smart_email_assistant_token';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const detail =
      typeof data === 'object' && data && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed with status ${res.status}`;
    throw new ApiError(detail, res.status);
  }
  return data as T;
}

export const api = {
  health: () => request<HealthStatus>('/api/health'),

  // Auth
  register: (payload: { full_name: string; email: string; password: string }) =>
    request<AuthResponse>('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  logout: () => request<{ message: string }>('/api/auth/logout', { method: 'POST' }),
  me: () => request<User>('/api/auth/me'),
  updateSettings: (payload: { daily_send_limit: number; auto_followup_send_enabled: boolean }) =>
    request<User>('/api/auth/settings', { method: 'PUT', body: JSON.stringify(payload) }),

  // Profile
  getProfile: () => request<UserProfile>('/api/profile'),
  updateProfile: (payload: Partial<UserProfile>) =>
    request<UserProfile>('/api/profile', { method: 'PUT', body: JSON.stringify(payload) }),
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<UserProfile>('/api/profile/resume', { method: 'POST', body: form });
  },

  // Email accounts
  listAccounts: () => request<EmailAccount[]>('/api/accounts'),
  getCapabilities: () => request<ProviderCapabilities>('/api/accounts/capabilities'),
  connectMockAccount: (payload: {
    email_address: string;
    display_name: string;
    seed_sample_emails: boolean;
  }) => request<EmailAccount>('/api/accounts/mock/connect', { method: 'POST', body: JSON.stringify(payload) }),
  getGmailAuthUrl: (includeSendScope: boolean, loginHint?: string) => {
    const qs = new URLSearchParams({ include_send_scope: String(includeSendScope) });
    if (loginHint) qs.set('login_hint', loginHint);
    return request<GmailAuthUrl>(`/api/accounts/gmail/auth-url?${qs.toString()}`);
  },
  disconnectAccount: (id: number) =>
    request<{ message: string }>(`/api/accounts/${id}`, { method: 'DELETE' }),

  // Discovery & Outreach
  discoverCompanies: (payload: {
    objective: OutreachObjective;
    industry: string;
    company_type: string;
    location: string;
    role: string;
    include_sample_directory?: boolean;
  }) =>
    request<CompanyWithContacts[]>('/api/outreach/discover', {
      method: 'POST',
      body: JSON.stringify({ include_sample_directory: false, ...payload }),
    }),
  inspectWebsite: (website_url: string, company_name = '') =>
    request<CompanyWithContacts>('/api/outreach/companies/inspect-website', {
      method: 'POST',
      body: JSON.stringify({ website_url, company_name }),
    }),
  listCompanies: () => request<CompanyWithContacts[]>('/api/outreach/companies'),
  importContacts: (items: Record<string, unknown>[]) =>
    request<CompanyWithContacts[]>('/api/outreach/contacts/import', {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),
  verifyContact: (contactId: number) =>
    request<Contact>(`/api/outreach/contacts/${contactId}/verify`, { method: 'POST' }),
  generateOutreach: (payload: Record<string, unknown>) =>
    request<OutreachEmail>('/api/outreach/generate', { method: 'POST', body: JSON.stringify(payload) }),
  listCampaigns: () => request<Campaign[]>('/api/outreach/campaigns'),
  updateOutreachEmail: (emailId: number, payload: { subject: string; body: string }) =>
    request<OutreachEmail>(`/api/outreach/emails/${emailId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  approveOutreach: (outreach_email_id: number, action: 'approve' | 'reject') =>
    request<OutreachEmail>('/api/outreach/approve', {
      method: 'POST',
      body: JSON.stringify({ outreach_email_id, action }),
    }),
  sendOutreach: (payload: {
    outreach_email_id: number;
    create_followup: boolean;
    followup_interval_days: number;
  }) => request<OutreachEmail>('/api/outreach/send', { method: 'POST', body: JSON.stringify(payload) }),
  registerOptOut: (payload: { email: string; reason: 'opt_out' | 'bounce' | 'manual'; notes: string }) =>
    request<SuppressedRecipient>('/api/outreach/opt-out', { method: 'POST', body: JSON.stringify(payload) }),
  listSuppressed: () => request<SuppressedRecipient[]>('/api/outreach/suppressed'),

  // Smart Inbox
  listInbox: (
    params: { category?: string; search?: string; include_archived?: boolean; page?: number; page_size?: number } = {}
  ) => {
    const query = new URLSearchParams();
    if (params.category && params.category !== 'ALL') query.set('category', params.category);
    if (params.search) query.set('search', params.search);
    if (params.include_archived) query.set('include_archived', 'true');
    if (params.page) query.set('page', String(params.page));
    if (params.page_size) query.set('page_size', String(params.page_size));
    const qs = query.toString();
    return request<InboxListResponse>(`/api/inbox${qs ? `?${qs}` : ''}`);
  },
  getThread: (threadId: number, refresh = false) =>
    request<ThreadConversation>(`/api/inbox/threads/${threadId}?refresh=${refresh}`),
  updateInboxMessage: (id: number, payload: { is_read?: boolean; is_important?: boolean; is_archived?: boolean }) =>
    request<InboxMessage>(`/api/inbox/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  syncInbox: (payload: { max_results?: number; page_token?: string; query?: string } = {}) =>
    request<InboxSyncResponse>('/api/inbox/sync', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  classifyInbox: () =>
    request<InboxMessage[]>('/api/inbox/classify', {
      method: 'POST',
      body: JSON.stringify({ reclassify_all: false }),
    }),

  // Replies
  listReplyDrafts: () => request<ReplyDraft[]>('/api/replies/drafts'),
  generateReply: (payload: {
    inbox_message_id?: number;
    recipient_email?: string;
    original_subject?: string;
    original_body?: string;
    user_hint: string;
    tone: EmailTone;
  }) => request<ReplyDraft>('/api/replies/generate', { method: 'POST', body: JSON.stringify(payload) }),
  improveReply: (payload: {
    draft_id: number;
    action: 'grammar' | 'rewrite' | 'shorten' | 'expand' | 'regenerate';
    tone?: EmailTone;
    extra_instruction?: string;
  }) => request<ReplyDraft>('/api/replies/improve', { method: 'POST', body: JSON.stringify(payload) }),
  updateReplyDraft: (id: number, payload: { subject: string; body: string; tone?: EmailTone }) =>
    request<ReplyDraft>(`/api/replies/drafts/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  approveReply: (draft_id: number) =>
    request<ReplyDraft>('/api/replies/approve', { method: 'POST', body: JSON.stringify({ draft_id }) }),
  sendReply: (draft_id: number) =>
    request<ReplyDraft>('/api/replies/send', { method: 'POST', body: JSON.stringify({ draft_id }) }),

  // Follow-ups
  listFollowUps: () => request<FollowUp[]>('/api/followups'),
  createFollowUp: (payload: {
    recipient_name: string;
    recipient_email: string;
    company_name: string;
    original_subject: string;
    interval_days: number;
    auto_send_permitted: boolean;
  }) => request<FollowUp>('/api/followups', { method: 'POST', body: JSON.stringify(payload) }),
  updateFollowUp: (
    id: number,
    payload: {
      interval_days?: number;
      suggested_subject?: string;
      suggested_body?: string;
      auto_send_permitted?: boolean;
      approve?: boolean;
    }
  ) => request<FollowUp>(`/api/followups/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  suggestFollowUp: (id: number) => request<FollowUp>(`/api/followups/${id}/suggest`, { method: 'POST' }),
  cancelFollowUp: (id: number) => request<FollowUp>(`/api/followups/${id}/cancel`, { method: 'POST' }),
  sendFollowUp: (id: number) => request<FollowUp>(`/api/followups/${id}/send`, { method: 'POST' }),
  checkFollowUpReplies: () =>
    request<{ checked: number; cancelled_by_reply: number; suppressed: number; overdue: number }>(
      '/api/followups/check-replies',
      { method: 'POST' }
    ),

  // Dashboard, Analytics & Agent
  getDashboardStats: () => request<DashboardStats>('/api/dashboard/stats'),
  getAnalytics: () => request<AnalyticsData>('/api/dashboard/analytics'),
  getAuditLogs: () => request<AuditLog[]>('/api/dashboard/audit-logs'),
  runAgent: (intent: string, context: Record<string, unknown> = {}) =>
    request<AgentRunResult>('/api/agent/run', { method: 'POST', body: JSON.stringify({ intent, context }) }),
  verifyAi: () =>
    request<{ ok: boolean; provider: string; model: string; message: string }>('/api/agent/verify-ai', {
      method: 'POST',
    }),
};
