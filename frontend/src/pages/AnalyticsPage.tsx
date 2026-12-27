import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3 } from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { api } from '../services/api';
import { Badge } from '../components/ui/Badge';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { CardSkeleton, Skeleton } from '../components/ui/Skeleton';

const PIE_COLORS = ['#10b981', '#0ea5e9', '#94a3b8', '#f43f5e'];

export const AnalyticsPage: React.FC = () => {
  const { data, loading, error } = useAsync(() => api.getAnalytics(), []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <CardSkeleton />
          <CardSkeleton />
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-6 w-6" />}
        title="Analytics unavailable"
        description={error || 'Unable to fetch analytics metrics.'}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Email Analytics</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Computed strictly from actual database records and synchronized Gmail activity.
          </p>
        </div>
        {data.excluded_demo_records > 0 && (
          <Badge variant="neutral">
            {data.excluded_demo_records} legacy demo record(s) excluded
          </Badge>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Outreach Approval Rate</p>
          <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">{data.approval_rate_pct}%</p>
          <p className="mt-1 text-xs text-slate-500">Drafts approved by human review vs total generated</p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Detected Reply Rate</p>
          <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">{data.response_rate_pct}%</p>
          <p className="mt-1 text-xs text-slate-500">Tracked outreach conversations that received a reply</p>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Outreach Funnel</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.outreach_funnel}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis dataKey="stage" tick={{ fontSize: 12 }} stroke="#94a3b8" />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} stroke="#94a3b8" />
                <Tooltip
                  contentStyle={{
                    borderRadius: '12px',
                    border: '1px solid #334155',
                    backgroundColor: '#0f172a',
                    color: '#f8fafc',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="count" fill="#4f46e5" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
            Smart Inbox Category Distribution
          </h3>
          <div className="h-64 flex items-center justify-center">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.inbox_distribution}
                  dataKey="count"
                  nameKey="category"
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={90}
                  paddingAngle={4}
                >
                  {data.inbox_distribution.map((entry, idx) => (
                    <Cell key={entry.category} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap justify-center gap-3 text-xs">
            {data.inbox_distribution.map((d, idx) => (
              <div key={d.category} className="flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }}
                />
                <span className="text-slate-600 dark:text-slate-300">
                  {d.category}: <strong>{d.count}</strong>
                </span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
};
