import React from 'react';

export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
  padding?: boolean;
}> = ({ children, className = '', padding = true }) => (
  <div
    className={`rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm ${
      padding ? 'p-5' : ''
    } ${className}`}
  >
    {children}
  </div>
);
