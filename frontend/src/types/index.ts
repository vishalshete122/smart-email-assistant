export type NavSection =
  | 'dashboard'
  | 'outreach'
  | 'discovery'
  | 'inbox'
  | 'replies'
  | 'followups'
  | 'analytics'
  | 'profile'
  | 'settings';

export type AIMode = 'live_gemini' | 'unconfigured' | 'mock_dev';

export interface AIStatusInfo {
  mode: AIMode;
  provider: string;
  configured: boolean;
  model: string;
  message: string;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  allow_mock_mode: boolean;
  database: { connected: boolean; backend: string };
  ai_mode: AIMode;
  ai_status: AIStatusInfo;
  gemini_model: string | null;
  gmail_oauth_configured: boolean;
  google_redirect_uri: string;
  microsoft_graph_configured: boolean;
  frontend_url: string;
  timestamp: string;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  daily_send_limit: number;
  auto_followup_send_enabled: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type ProfileObjective =
  | 'find_job'
  | 'find_freelance_clients'
  | 'find_internships'
  | 'business_networking'
  | 'other_professional_outreach';

export interface UserProfile {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  headline: string;
  skills: string[];
  experience: string;
  education: string;
  professional_domain: string;
  target_job_roles: string[];
  freelance_services: string[];
  portfolio_url: string;
  linkedin_url: string;
  objective: ProfileObjective;
  resume_filename: string | null;
  resume_excerpt: string;
  updated_at: string;
}

export interface EmailAccount {
  id: number;
  provider: 'gmail' | 'microsoft_graph' | 'mock';
  email_address: string;
  display_name: string;
  is_mock: boolean;
  is_active: boolean;
  scopes: string;
  has_send_scope: boolean;
  last_synced_at: string | null;
  created_at: string;
}

export interface ProviderCapabilities {
  gmail_oauth_configured: boolean;
  google_redirect_uri: string;
  microsoft_graph_configured: boolean;
  microsoft_graph_status: string;
  mock_mode_available: boolean;
  recommended_gmail_scopes: string[];
}

export interface GmailAuthUrl {
  configured: boolean;
  auth_url: string | null;
  scopes: string[];
  redirect_uri: string;
  message: string;
}

export interface Contact {
  id: number;
  company_id: number;
  company_name: string;
  company_industry: string;
  company_website: string;
  company_location: string;
  full_name: string | null;
  role: string;
  email: string | null;
  source_url: string;
  source_type: string;
  verification_status: string;
  verification_notes: string;
  opted_out: boolean;
  is_sample_data: boolean;
  created_at: string;
}

export interface CompanyWithContacts {
  id: number;
  name: string;
  industry: string;
  company_type: string;
  location: string;
  website: string;
  description: string;
  opportunity_context: string;
  source_name: string;
  source_url: string;
  is_sample_data: boolean;
  contacts: Contact[];
}

export type OutreachObjective =
  | 'job_opportunity'
  | 'internship'
  | 'freelance_project'
  | 'client_acquisition'
  | 'business_collaboration';

export type EmailTone = 'professional' | 'friendly' | 'formal' | 'concise' | 'detailed';

export interface OutreachEmail {
  id: number;
  campaign_id: number;
  company_id: number | null;
  contact_id: number | null;
  recipient_name: string;
  recipient_email: string;
  company_name: string;
  subject: string;
  body: string;
  personalization_notes: string;
  ai_provider_used: string;
  status: 'draft' | 'approved' | 'rejected' | 'sent' | 'failed';
  approved_by_user: boolean;
  approved_at: string | null;
  sent_at: string | null;
  provider_message_id: string | null;
  provider_thread_id: string | null;
  delivery_mode: string;
  is_demo: boolean;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface Campaign {
  id: number;
  name: string;
  objective: string;
  target_industry: string;
  target_location: string;
  target_role: string;
  status: string;
  created_at: string;
  emails: OutreachEmail[];
}

export interface SuppressedRecipient {
  id: number;
  email: string;
  reason: string;
  notes: string;
  created_at: string;
}

export type InboxCategory = 'IMPORTANT' | 'NORMAL' | 'LOW_PRIORITY' | 'SUSPICIOUS';

export interface InboxMessage {
  id: number;
  email_account_id: number;
  thread_id: number | null;
  provider_message_id: string;
  provider_thread_id: string;
  rfc_message_id: string;
  sender_name: string;
  sender_email: string;
  recipient_email: string;
  subject: string;
  snippet: string;
  body_text: string;
  body_html_sanitized: string;
  received_at: string;
  direction: string;
  category: InboxCategory;
  priority_score: number;
  ai_summary: string;
  classification_reason: string;
  security_flags: string[];
  is_read: boolean;
  is_important: boolean;
  is_archived: boolean;
  is_demo: boolean;
}

export interface InboxListResponse {
  items: InboxMessage[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  category_counts: Record<InboxCategory, number>;
  has_demo_data: boolean;
}

export interface ThreadConversation {
  thread_id: number;
  provider_thread_id: string;
  subject: string;
  messages: InboxMessage[];
}

export interface InboxSyncResponse {
  synced_count: number;
  duplicates_skipped: number;
  classified_count: number;
  account_email: string;
  delivery_mode: string;
  next_page_token: string | null;
  ai_classification_skipped: boolean;
  ai_warning: string | null;
  message: string;
}

export interface ReplyDraft {
  id: number;
  inbox_message_id: number | null;
  recipient_email: string;
  original_subject: string;
  original_body_excerpt: string;
  user_hint: string;
  tone: EmailTone;
  subject: string;
  body: string;
  ai_provider_used: string;
  status: 'draft' | 'approved' | 'sent' | 'failed';
  approved_by_user: boolean;
  approved_at: string | null;
  sent_at: string | null;
  provider_message_id: string | null;
  delivery_mode: string;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
}

export interface FollowUp {
  id: number;
  outreach_email_id: number | null;
  inbox_message_id: number | null;
  provider_thread_id: string | null;
  recipient_name: string;
  recipient_email: string;
  company_name: string;
  original_subject: string;
  interval_days: number;
  attempt_number: number;
  due_at: string;
  suggested_subject: string;
  suggested_body: string;
  status:
    | 'pending'
    | 'overdue'
    | 'approved'
    | 'sent'
    | 'cancelled_reply_received'
    | 'suppressed'
    | 'cancelled';
  auto_send_permitted: boolean;
  approved_by_user: boolean;
  approved_at: string | null;
  sent_at: string | null;
  cancellation_reason: string;
  is_demo: boolean;
  is_overdue: boolean;
  created_at: string;
  updated_at: string;
}

export interface ActivityPoint {
  date: string;
  sent: number;
  replies: number;
  followups: number;
}

export interface DashboardStats {
  total_emails_sent: number;
  real_emails_sent: number;
  demo_emails_sent: number;
  total_replies_received: number;
  pending_followups: number;
  overdue_followups: number;
  important_inbox_emails: number;
  suspicious_inbox_emails: number;
  outreach_response_rate_pct: number;
  daily_send_used: number;
  daily_send_limit: number;
  contains_demo_data: boolean;
  excluded_demo_records: number;
  ai_mode: AIMode;
  ai_model: string | null;
  ai_status_message: string;
  email_mode: string;
  gmail_sync_status: string;
  allow_mock_mode: boolean;
  outreach_activity: ActivityPoint[];
  inbox_categories: { category: string; count: number }[];
  recent_activity: {
    id: string;
    type: string;
    title: string;
    subtitle: string;
    status: string;
    timestamp: string;
    is_demo: boolean;
  }[];
  connected_accounts: {
    id: number;
    provider: string;
    email_address: string;
    is_mock: boolean;
    is_active: boolean;
    has_send_scope: boolean;
    last_synced_at: string | null;
  }[];
}

export interface AnalyticsData {
  contains_demo_data: boolean;
  excluded_demo_records: number;
  outreach_funnel: { stage: string; count: number }[];
  inbox_distribution: { category: string; count: number }[];
  followup_breakdown: { status: string; count: number }[];
  daily_activity: ActivityPoint[];
  response_rate_pct: number;
  approval_rate_pct: number;
}

export interface AuditLog {
  id: number;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AgentRunResult {
  selected_tools: string[];
  provider_used: string;
  summary: string;
  traces: {
    tool_name: string;
    permission_checked: boolean;
    requires_user_approval: boolean;
    status: string;
    summary: string;
  }[];
  result: Record<string, unknown>;
}
