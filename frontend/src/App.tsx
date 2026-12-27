import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { ToastProvider, useToast } from './context/ToastContext';
import { AppLayout } from './layouts/AppLayout';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { FollowUpsPage } from './pages/FollowUpsPage';
import { InboxPage } from './pages/InboxPage';
import { OutreachPage } from './pages/OutreachPage';
import { ProfilePage } from './pages/ProfilePage';
import { ReplyAssistantPage } from './pages/ReplyAssistantPage';
import { SettingsPage } from './pages/SettingsPage';
import { api } from './services/api';
import type { Contact, HealthStatus, InboxMessage, NavSection } from './types';
import { ToastContainer } from './components/ui/ToastContainer';

const AppShell: React.FC = () => {
  const { user, loading } = useAuth();
  const { notify } = useToast();
  const [section, setSection] = useState<NavSection>('dashboard');
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [selectedContact, setSelectedContact] = useState<Contact | null>(null);
  const [replyMessage, setReplyMessage] = useState<InboxMessage | null>(null);
  const oauthHandledRef = useRef(false);

  const loadHealth = useCallback(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  // Handle Google OAuth 2.0 redirect callback parameters gracefully (idempotent under React StrictMode)
  useEffect(() => {
    if (oauthHandledRef.current) return;
    const params = new URLSearchParams(window.location.search);
    const oauthStatus = params.get('gmail_oauth');
    if (!oauthStatus) return;
    oauthHandledRef.current = true;

    if (oauthStatus === 'success') {
      const email = params.get('email') || 'your Gmail account';
      const sendEnabled = params.get('send_enabled') === 'true';
      notify(
        'Gmail Connected',
        'success',
        `Connected ${email} (${sendEnabled ? 'Read & Send permissions' : 'Read-Only permission'}). You can now sync your Smart Inbox.`
      );
      setSection('settings');
    } else if (oauthStatus === 'error') {
      const msg = params.get('message') || 'Google OAuth authorization did not complete.';
      notify('Gmail Connection Error', 'error', msg);
      setSection('settings');
    }

    // Clean OAuth query params from URL without reloading
    window.history.replaceState({}, document.title, window.location.pathname);
    loadHealth();
  }, [notify, loadHealth]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950">
        <div className="flex flex-col items-center gap-3">
          <div className="h-9 w-9 animate-spin rounded-full border-4 border-indigo-600 border-t-transparent" />
          <p className="text-xs font-medium text-slate-500">Loading Smart Email Assistant...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthPage health={health} />;
  }

  return (
    <AppLayout activeSection={section} onNavigate={setSection} health={health}>
      {section === 'dashboard' && <DashboardPage onNavigate={setSection} />}
      {section === 'outreach' && (
        <OutreachPage
          preselectedContact={selectedContact}
          onClearPreselected={() => setSelectedContact(null)}
        />
      )}
      {section === 'discovery' && (
        <DiscoveryPage
          onStartOutreach={(contact) => {
            setSelectedContact(contact);
            setSection('outreach');
          }}
        />
      )}
      {section === 'inbox' && (
        <InboxPage
          onNavigate={setSection}
          onReplyToMessage={(msg) => {
            setReplyMessage(msg);
            setSection('replies');
          }}
        />
      )}
      {section === 'replies' && (
        <ReplyAssistantPage
          targetMessage={replyMessage}
          onClearTarget={() => setReplyMessage(null)}
        />
      )}
      {section === 'followups' && <FollowUpsPage />}
      {section === 'analytics' && <AnalyticsPage />}
      {section === 'profile' && <ProfilePage />}
      {section === 'settings' && <SettingsPage health={health} />}
    </AppLayout>
  );
};

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <AppShell />
          <ToastContainer />
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
