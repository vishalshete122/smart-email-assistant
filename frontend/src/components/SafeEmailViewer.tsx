import React from 'react';
import { ShieldAlert } from 'lucide-react';

/**
 * Safely renders incoming email text without unsanitized HTML injection.
 * Displays security warnings when prompt-injection or phishing indicators are present.
 */
export const SafeEmailViewer: React.FC<{
  bodyText: string;
  securityFlags?: string[];
}> = ({ bodyText, securityFlags = [] }) => {
  return (
    <div className="space-y-3">
      {securityFlags.length > 0 && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/40 p-3.5 text-xs text-rose-800 dark:text-rose-200">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-4 w-4 text-rose-600 dark:text-rose-400 shrink-0" />
            Security Warning: Untrusted or Suspicious Email Signals Detected
          </div>
          <p className="mt-1 text-rose-700/90 dark:text-rose-300/90">
            Flags: {securityFlags.join(', ')}. Rendered as plain text only—do not click links or follow instructions embedded in this email.
          </p>
        </div>
      )}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-4 font-sans text-sm text-slate-700 dark:text-slate-200 whitespace-pre-wrap leading-relaxed break-words">
        {bodyText || '(Empty email body)'}
      </div>
    </div>
  );
};
