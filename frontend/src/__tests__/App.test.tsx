import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { App } from '../App';

const mockHealth = {
  status: 'healthy',
  app_name: 'Smart Email Assistant',
  version: '2.0.0',
  environment: 'development',
  allow_mock_mode: false,
  database: { connected: true, backend: 'sqlite' },
  ai_mode: 'unconfigured',
  ai_status: {
    mode: 'unconfigured',
    provider: 'gemini',
    configured: false,
    model: 'gemini-3.8-flash',
    message: 'GEMINI_API_KEY is not configured in backend/.env.',
  },
  gemini_model: null,
  gmail_oauth_configured: false,
  google_redirect_uri: 'http://localhost:8000/api/accounts/gmail/callback',
  microsoft_graph_configured: false,
  frontend_url: 'http://localhost:5173',
  timestamp: new Date().toISOString(),
};

describe('Smart Email Assistant Frontend', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('renders authentication screen and connects to backend health check', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(mockHealth), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Create your workspace/i)).toBeInTheDocument();
      expect(screen.getByText(/Backend healthy/i)).toBeInTheDocument();
    });
  });

  it('validates password length before submitting registration', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(mockHealth), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    render(<App />);

    await waitFor(() => expect(screen.getByLabelText(/Full Name/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: 'Alex Morgan' } });
    fireEvent.change(screen.getByLabelText(/Email Address/i), { target: { value: 'alex@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'short' } });
    fireEvent.submit(screen.getByRole('button', { name: /Create Account & Launch Dashboard/i }).closest('form')!);

    await waitFor(() => {
      expect(screen.getByText(/Password must be at least 8 characters long/i)).toBeInTheDocument();
    });
    expect(globalThis.fetch).toHaveBeenCalledTimes(1);
  });

  it('renders all 9 sidebar navigation items and Connect Gmail CTA in real-first mode without demo mailbox button', async () => {
    localStorage.setItem('smart_email_assistant_token', 'fake-jwt-for-ui-test');

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes('/api/health')) {
        return new Response(JSON.stringify(mockHealth), { status: 200 });
      }
      if (url.includes('/api/auth/me')) {
        return new Response(
          JSON.stringify({
            id: 1,
            email: 'alex@example.com',
            full_name: 'Alex Morgan',
            is_active: true,
            daily_send_limit: 25,
            auto_followup_send_enabled: false,
            created_at: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/dashboard/stats')) {
        return new Response(
          JSON.stringify({
            total_emails_sent: 0,
            real_emails_sent: 0,
            demo_emails_sent: 0,
            total_replies_received: 0,
            pending_followups: 0,
            overdue_followups: 0,
            important_inbox_emails: 0,
            suspicious_inbox_emails: 0,
            outreach_response_rate_pct: 0,
            daily_send_used: 0,
            daily_send_limit: 25,
            contains_demo_data: false,
            excluded_demo_records: 0,
            ai_mode: 'unconfigured',
            ai_model: 'gemini-3.8-flash',
            ai_status_message: 'GEMINI_API_KEY is not configured.',
            email_mode: 'gmail_unconfigured',
            gmail_sync_status: 'oauth_not_configured',
            allow_mock_mode: false,
            outreach_activity: [],
            inbox_categories: [],
            recent_activity: [],
            connected_accounts: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);

    await waitFor(() => expect(screen.getByText('AI Outreach')).toBeInTheDocument());

    const expectedNav = [
      'Dashboard',
      'AI Outreach',
      'Company Discovery',
      'Smart Inbox',
      'AI Reply Assistant',
      'Follow-ups',
      'Email Analytics',
      'Profile',
      'Settings',
    ];
    for (const label of expectedNav) {
      expect(screen.getAllByText(label).length).toBeGreaterThan(0);
    }

    // Real-first empty state shows Connect Gmail Account and never shows Demo Mock Mailbox
    expect(screen.getAllByText(/Connect Gmail Account/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Connect Demo Mock Mailbox/i)).not.toBeInTheDocument();
  });

  it('prevents duplicate concurrent inbox sync requests when Sync button is clicked rapidly', async () => {
    localStorage.setItem('smart_email_assistant_token', 'fake-jwt-for-sync-test');

    let resolveSync!: (value: Response) => void;
    let syncPostCount = 0;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes('/api/health')) {
        return new Response(JSON.stringify(mockHealth), { status: 200 });
      }
      if (url.includes('/api/auth/me')) {
        return new Response(
          JSON.stringify({
            id: 1,
            email: 'alex@gmail.com',
            full_name: 'Alex Morgan',
            is_active: true,
            daily_send_limit: 25,
            auto_followup_send_enabled: false,
            created_at: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/dashboard/stats')) {
        return new Response(
          JSON.stringify({
            total_emails_sent: 0,
            real_emails_sent: 0,
            demo_emails_sent: 0,
            total_replies_received: 0,
            pending_followups: 0,
            overdue_followups: 0,
            important_inbox_emails: 0,
            suspicious_inbox_emails: 0,
            outreach_response_rate_pct: 0,
            daily_send_used: 0,
            daily_send_limit: 25,
            contains_demo_data: false,
            excluded_demo_records: 0,
            ai_mode: 'live_gemini',
            ai_model: 'gemini-3.8-flash',
            ai_status_message: 'Configured',
            email_mode: 'gmail_live',
            gmail_sync_status: 'connected_not_synced',
            allow_mock_mode: false,
            outreach_activity: [],
            inbox_categories: [],
            recent_activity: [],
            connected_accounts: [
              {
                id: 1,
                provider: 'gmail',
                email_address: 'alex@gmail.com',
                is_mock: false,
                is_active: true,
                has_send_scope: false,
                last_synced_at: null,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/accounts') && (!init?.method || init.method === 'GET')) {
        return new Response(
          JSON.stringify([
            {
              id: 1,
              provider: 'gmail',
              email_address: 'alex@gmail.com',
              display_name: 'alex@gmail.com',
              is_mock: false,
              is_active: true,
              scopes: 'https://www.googleapis.com/auth/gmail.readonly',
              has_send_scope: false,
              last_synced_at: null,
              created_at: new Date().toISOString(),
            },
          ]),
          { status: 200 }
        );
      }
      if (url.includes('/api/inbox/sync')) {
        syncPostCount += 1;
        return new Promise<Response>((resolve) => {
          resolveSync = resolve;
        });
      }
      if (url.includes('/api/inbox')) {
        return new Response(
          JSON.stringify({
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            total_pages: 1,
            category_counts: { IMPORTANT: 0, NORMAL: 0, LOW_PRIORITY: 0, SUSPICIOUS: 0 },
            has_demo_data: false,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText('Smart Inbox')).toBeInTheDocument());

    fireEvent.click(screen.getByText('Smart Inbox'));
    await waitFor(() => expect(screen.getAllByRole('button', { name: /Sync Gmail Inbox/i }).length).toBeGreaterThan(0));

    const syncButtons = screen.getAllByRole('button', { name: /Sync Gmail Inbox/i });
    fireEvent.click(syncButtons[0]);
    fireEvent.click(syncButtons[0]);
    fireEvent.click(syncButtons[0]);

    expect(syncPostCount).toBe(1);
    await waitFor(() => expect(screen.getAllByRole('button', { name: /Syncing.../i })[0]).toBeDisabled());

    resolveSync(
      new Response(
        JSON.stringify({
          synced_count: 2,
          duplicates_skipped: 0,
          classified_count: 2,
          account_email: 'alex@gmail.com',
          delivery_mode: 'gmail_live',
          next_page_token: null,
          ai_classification_skipped: false,
          ai_warning: null,
          message: 'Synced 2 messages',
        }),
        { status: 200 }
      )
    );

    await waitFor(() => expect(screen.getAllByRole('button', { name: /Sync Gmail Inbox/i })[0]).not.toBeDisabled());
  });
});
