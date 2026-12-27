import React, { useState } from 'react';
import {
  BarChart3,
  Bot,
  Building2,
  Clock,
  Inbox,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  MessageSquareReply,
  Moon,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  UserCircle2,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { AgentRunResult, HealthStatus, NavSection } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';

interface AppLayoutProps {
  activeSection: NavSection;
  onNavigate: (section: NavSection) => void;
  health: HealthStatus | null;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'outreach', label: 'AI Outreach', icon: Send },
  { id: 'discovery', label: 'Company Discovery', icon: Building2 },
  { id: 'inbox', label: 'Smart Inbox', icon: Inbox },
  { id: 'replies', label: 'AI Reply Assistant', icon: MessageSquareReply },
  { id: 'followups', label: 'Follow-ups', icon: Clock },
  { id: 'analytics', label: 'Email Analytics', icon: BarChart3 },
  { id: 'profile', label: 'Profile', icon: UserCircle2 },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export const AppLayout: React.FC<AppLayoutProps> = ({
  activeSection,
  onNavigate,
  health,
  children,
}) => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { notify } = useToast();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);
  const [agentIntent, setAgentIntent] = useState('');
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentResult, setAgentResult] = useState<AgentRunResult | null>(null);

  const handleRunAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentIntent.trim()) return;
    setAgentLoading(true);
    try {
      const res = await api.runAgent(agentIntent.trim());
      setAgentResult(res);
      notify('AI Agent Orchestrator completed', 'success', `Selected ${res.selected_tools.length} tool(s).`);
    } catch (err) {
      notify('Agent error', 'error', err instanceof Error ? err.message : 'Unable to execute agent');
    } finally {
      setAgentLoading(false);
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5 border-b border-slate-200/80 dark:border-slate-800">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-md shadow-indigo-600/25">
          <Mail className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-bold tracking-tight text-slate-900 dark:text-white truncate">
            Smart Email Assistant
          </p>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">AI Productivity Platform</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Main navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                onNavigate(item.id);
                setMobileOpen(false);
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                active
                  ? 'bg-indigo-600 text-white shadow-sm shadow-indigo-600/25'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800/70'
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-white' : 'text-slate-400'}`} />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-200/80 dark:border-slate-800 p-4 space-y-3">
        <div className="rounded-xl bg-slate-50 dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-600 dark:text-slate-300 truncate">
              {user?.full_name}
            </span>
            <ShieldCheck className="h-4 w-4 text-emerald-500 shrink-0" />
          </div>
          <p className="text-[11px] text-slate-400 truncate mt-0.5">{user?.email}</p>
        </div>
        <Button
          variant="outline"
          size="sm"
          className="w-full"
          icon={<LogOut className="h-3.5 w-3.5" />}
          onClick={() => void logout()}
        >
          Sign Out
        </Button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 border-r border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-950/95 z-30">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative flex w-64 max-w-[85vw] flex-col bg-white dark:bg-slate-950 shadow-2xl z-50">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Close sidebar"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col lg:pl-64 min-w-0">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-slate-200/80 dark:border-slate-800 bg-white/85 dark:bg-slate-950/85 backdrop-blur-md px-4 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-xl p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-base sm:text-lg font-semibold text-slate-900 dark:text-white truncate">
              {NAV_ITEMS.find((i) => i.id === activeSection)?.label || 'Dashboard'}
            </h1>
          </div>

          <div className="flex items-center gap-2 sm:gap-2.5 flex-wrap justify-end">
            {health && (
              <>
                <Badge
                  variant={
                    health.ai_mode === 'live_gemini'
                      ? 'emerald'
                      : health.ai_mode === 'mock_dev'
                      ? 'amber'
                      : 'rose'
                  }
                >
                  <Sparkles className="h-3 w-3" />
                  {health.ai_mode === 'live_gemini'
                    ? `Gemini Live${health.gemini_model ? ` (${health.gemini_model})` : ''}`
                    : health.ai_mode === 'mock_dev'
                    ? 'Dev Mock AI'
                    : 'Gemini Key Needed'}
                </Badge>
                <Badge
                  variant={health.gmail_oauth_configured ? 'sky' : 'neutral'}
                  className="hidden sm:inline-flex"
                >
                  {health.gmail_oauth_configured ? 'Gmail OAuth Ready' : 'Gmail OAuth Unconfigured'}
                </Badge>
              </>
            )}

            <Button
              variant="outline"
              size="sm"
              icon={<Bot className="h-4 w-4 text-indigo-500" />}
              onClick={() => setAgentOpen(true)}
            >
              <span className="hidden sm:inline">AI Agent</span>
            </Button>

            <button
              onClick={toggleTheme}
              className="rounded-xl border border-slate-200 dark:border-slate-700 p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
              aria-label="Toggle color theme"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto animate-fade-in">
          {children}
        </main>
      </div>

      {/* Modular AI Agent Orchestrator Modal */}
      {agentOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-2xl max-h-[85vh] flex flex-col animate-slide-up">
            <div className="flex items-center justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                    AI Agent Orchestrator
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Routes natural-language intents across 9 modular tools with explicit sending safeguards.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setAgentOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleRunAgent} className="mt-4 space-y-3">
              <div className="flex flex-wrap gap-2">
                {[
                  'Analyze my profile strengths',
                  'Discover SaaS companies and check pending follow-ups',
                  'Triage my inbox and summarize the latest email',
                  'Try to send email directly (tests approval guardrail)',
                ].map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => setAgentIntent(sample)}
                    className="rounded-full border border-slate-200 dark:border-slate-700 px-3 py-1 text-xs text-slate-600 dark:text-slate-300 hover:bg-indigo-50 dark:hover:bg-indigo-950/50 hover:text-indigo-600 dark:hover:text-indigo-300 transition"
                  >
                    {sample}
                  </button>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  className="input-field"
                  placeholder="Describe what you want the Smart Email Agent to analyze or prepare..."
                  value={agentIntent}
                  onChange={(e) => setAgentIntent(e.target.value)}
                />
                <Button type="submit" loading={agentLoading}>
                  Run
                </Button>
              </div>
            </form>

            {agentResult && (
              <div className="mt-4 overflow-y-auto space-y-3 pr-1">
                <div className="rounded-xl bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-200/70 dark:border-indigo-800/50 p-3.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-indigo-800 dark:text-indigo-200">
                      Orchestrator Plan ({agentResult.provider_used})
                    </span>
                    <div className="flex gap-1.5 flex-wrap">
                      {agentResult.selected_tools.map((t) => (
                        <Badge key={t} variant="indigo">
                          {t}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <p className="mt-1.5 text-slate-600 dark:text-slate-300">{agentResult.summary}</p>
                </div>

                {agentResult.traces.map((trace) => (
                  <div
                    key={trace.tool_name}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900 dark:text-white">{trace.tool_name}</span>
                      <Badge
                        variant={
                          trace.status === 'completed'
                            ? 'emerald'
                            : 'rose'
                        }
                      >
                        {trace.status}
                      </Badge>
                    </div>
                    <p className="text-slate-600 dark:text-slate-300">{trace.summary}</p>
                  </div>
                ))}

                <pre className="rounded-xl bg-slate-900 text-slate-100 p-3.5 text-xs overflow-x-auto">
                  {JSON.stringify(agentResult.result, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
