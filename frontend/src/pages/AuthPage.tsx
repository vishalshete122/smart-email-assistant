import React, { useState } from 'react';
import { CheckCircle2, Lock, Mail, ShieldCheck, Sparkles, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { HealthStatus } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';

export const AuthPage: React.FC<{ health: HealthStatus | null }> = ({ health }) => {
  const { login, register } = useAuth();
  const { notify } = useToast();
  const [mode, setMode] = useState<'login' | 'register'>('register');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === 'register' && fullName.trim().length < 2) {
      setError('Please enter your full name (at least 2 characters).');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }

    setSubmitting(true);
    try {
      if (mode === 'register') {
        await register(fullName.trim(), email.trim(), password);
        notify('Account created', 'success', 'Welcome to Smart Email Assistant!');
      } else {
        await login(email.trim(), password);
        notify('Signed in', 'success', 'Welcome back!');
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Authentication failed.';
      setError(msg);
      notify('Authentication error', 'error', msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-slate-50 dark:bg-slate-950">
      {/* Left Feature Showcase */}
      <div className="hidden lg:flex flex-col justify-between bg-gradient-to-br from-indigo-600 via-indigo-700 to-slate-900 p-12 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15 backdrop-blur-md">
            <Mail className="h-6 w-6 text-white" />
          </div>
          <div>
            <p className="text-lg font-bold tracking-tight">Smart Email Assistant</p>
            <p className="text-xs text-indigo-200">Full-Stack AI Email Productivity Platform</p>
          </div>
        </div>

        <div className="space-y-6 max-w-lg">
          <h2 className="text-3xl font-bold leading-tight">
            Automate professional outreach, triage your inbox, and craft thoughtful replies—with you in control.
          </h2>
          <p className="text-sm text-indigo-100/90 leading-relaxed">
            Built for job seekers, freelancers, students, and founders. Connect your real Gmail account via Google OAuth 2.0,
            power classification and drafting with Google Gemini API, and approve every outbound message before delivery.
          </p>
          <div className="grid gap-3 pt-2">
            {[
              'AI Cold Email Outreach grounded strictly in your profile & authorized contacts',
              'Smart Inbox triage: IMPORTANT, NORMAL, LOW PRIORITY & SUSPICIOUS detection',
              'Hint-based AI Reply Assistant with 5 tones & zero fabricated commitments',
              'Follow-up tracker that auto-cancels the moment a reply arrives',
            ].map((item) => (
              <div key={item} className="flex items-center gap-2.5 text-sm text-indigo-50">
                <CheckCircle2 className="h-4 w-4 text-emerald-300 shrink-0" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs text-indigo-200">
          <ShieldCheck className="h-4 w-4 text-emerald-300" />
          <span>Encrypted OAuth token storage • Zero unsanitized HTML • Full audit logs</span>
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex flex-col items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5 lg:hidden">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
                <Mail className="h-5 w-5" />
              </div>
              <span className="font-bold text-slate-900 dark:text-white">Smart Email Assistant</span>
            </div>
            {health && (
              <Badge variant={health.status === 'healthy' ? 'emerald' : 'rose'}>
                <Sparkles className="h-3 w-3" />
                Backend {health.status} (
                {health.ai_mode === 'live_gemini'
                  ? 'Gemini Live'
                  : health.ai_mode === 'mock_dev'
                  ? 'Dev Mock AI'
                  : 'Gemini Unconfigured'}
                )
              </Badge>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-7 shadow-xl shadow-slate-200/40 dark:shadow-none">
            <div className="flex rounded-xl bg-slate-100 dark:bg-slate-800 p-1 mb-6">
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition ${
                  mode === 'register'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                Create Account
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition ${
                  mode === 'login'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                Sign In
              </button>
            </div>

            <h1 className="text-xl font-bold text-slate-900 dark:text-white">
              {mode === 'register' ? 'Create your workspace' : 'Welcome back'}
            </h1>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              {mode === 'register'
                ? 'Create your personal account, then connect Gmail via OAuth 2.0 in Settings.'
                : 'Sign in with your Smart Email Assistant credentials.'}
            </p>

            {error && (
              <div className="mt-4 rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-300">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              {mode === 'register' && (
                <div>
                  <label className="label-text" htmlFor="auth-fullname">
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                    <input
                      id="auth-fullname"
                      type="text"
                      required
                      className="input-field pl-10"
                      placeholder="Alex Morgan"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="label-text" htmlFor="auth-email">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                  <input
                    id="auth-email"
                    type="email"
                    required
                    className="input-field pl-10"
                    placeholder="alex@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </div>

              <div>
                <label className="label-text" htmlFor="auth-password">
                  Password
                </label>
                <div className="relative">
                  <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                  <input
                    id="auth-password"
                    type="password"
                    required
                    minLength={8}
                    className="input-field pl-10"
                    placeholder="Minimum 8 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
              </div>

              <Button type="submit" loading={submitting} className="w-full" size="lg">
                {mode === 'register' ? 'Create Account & Launch Dashboard' : 'Sign In'}
              </Button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
