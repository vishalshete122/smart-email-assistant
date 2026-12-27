import React, { useState } from 'react';
import {
  Ban,
  Building2,
  CheckCircle2,
  ExternalLink,
  Globe,
  Plus,
  Search,
  Send,
  ShieldCheck,
} from 'lucide-react';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { Contact, OutreachObjective } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';

export const DiscoveryPage: React.FC<{
  onStartOutreach: (contact: Contact) => void;
}> = ({ onStartOutreach }) => {
  const { notify } = useToast();
  const { data: companies, loading, reload } = useAsync(() => api.listCompanies(), []);
  const [objective, setObjective] = useState<OutreachObjective>('job_opportunity');
  const [industry, setIndustry] = useState('');
  const [companyType, setCompanyType] = useState('');
  const [location, setLocation] = useState('');
  const [role, setRole] = useState('');
  const [discovering, setDiscovering] = useState(false);

  // Inspect any real company official website
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [websiteCompanyName, setWebsiteCompanyName] = useState('');
  const [inspecting, setInspecting] = useState(false);

  // Manual user-provided authorized contact import
  const [showImport, setShowImport] = useState(false);
  const [impCompany, setImpCompany] = useState('');
  const [impIndustry, setImpIndustry] = useState('');
  const [impWebsite, setImpWebsite] = useState('');
  const [impContactName, setImpContactName] = useState('');
  const [impRole, setImpRole] = useState('');
  const [impEmail, setImpEmail] = useState('');
  const [impSourceUrl, setImpSourceUrl] = useState('');
  const [importing, setImporting] = useState(false);

  const handleDiscover = async (e: React.FormEvent) => {
    e.preventDefault();
    setDiscovering(true);
    try {
      const results = await api.discoverCompanies({
        objective,
        industry,
        company_type: companyType,
        location,
        role,
        include_sample_directory: false,
      });
      notify(
        'Public Discovery Complete',
        'success',
        `Discovered ${results.length} real organization(s) from public hiring directories matched to your profile & filters.`
      );
      await reload();
    } catch (err) {
      notify('Discovery Error', 'error', err instanceof Error ? err.message : 'Unable to query public sources');
    } finally {
      setDiscovering(false);
    }
  };

  const handleInspectWebsite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!websiteUrl.trim()) return;
    setInspecting(true);
    try {
      const res = await api.inspectWebsite(websiteUrl.trim(), websiteCompanyName.trim());
      const foundEmail = res.contacts.find((c) => c.email)?.email;
      notify(
        'Website Inspected',
        'info',
        foundEmail
          ? `Found publicly listed contact ${foundEmail} on ${res.name}'s official website.`
          : `Added ${res.name}. No public email was listed on their pages (never guessed).`
      );
      setWebsiteUrl('');
      setWebsiteCompanyName('');
      await reload();
    } catch (err) {
      notify('Website Inspection Failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setInspecting(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!impCompany.trim()) return;
    setImporting(true);
    try {
      await api.importContacts([
        {
          company_name: impCompany.trim(),
          industry: impIndustry.trim(),
          website: impWebsite.trim(),
          contact_name: impContactName.trim() || null,
          role: impRole.trim(),
          email: impEmail.trim() || null,
          source_url: impSourceUrl.trim(),
        },
      ]);
      notify('Contact Imported', 'success', `Added authorized contact for ${impCompany}.`);
      setImpCompany('');
      setImpIndustry('');
      setImpWebsite('');
      setImpContactName('');
      setImpRole('');
      setImpEmail('');
      setImpSourceUrl('');
      setShowImport(false);
      await reload();
    } catch (err) {
      notify('Import Failed', 'error', err instanceof Error ? err.message : 'Error');
    } finally {
      setImporting(false);
    }
  };

  const handleVerify = async (contactId: number) => {
    try {
      const updated = await api.verifyContact(contactId);
      notify('Verification Checked', 'info', `${updated.verification_status}: ${updated.verification_notes}`);
      await reload();
    } catch (err) {
      notify('Check Failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleOptOut = async (email: string) => {
    try {
      await api.registerOptOut({ email, reason: 'opt_out', notes: 'Marked opt-out from Discovery view' });
      notify('Recipient Suppressed', 'warning', `${email} added to opt-out suppression list.`);
      await reload();
    } catch (err) {
      notify('Suppression Failed', 'error', err instanceof Error ? err.message : 'Error');
    }
  };

  const statusVariant = (status: string) => {
    if (status === 'publicly_listed' || status === 'user_verified') return 'emerald' as const;
    if (status === 'format_checked') return 'sky' as const;
    if (status === 'opted_out' || status === 'invalid') return 'rose' as const;
    return 'amber' as const;
  };

  return (
    <div className="space-y-6">
      {/* Live Public Company Discovery Controls */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              Live Public Company & Contact Discovery
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Queries free public hiring APIs (Remotive & Arbeitnow) using your profile, skills, and filters. Never guesses or fabricates email addresses.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            icon={<Plus className="h-4 w-4" />}
            onClick={() => setShowImport((v) => !v)}
          >
            {showImport ? 'Close Import' : 'Add Authorized Contact'}
          </Button>
        </div>

        <form onSubmit={handleDiscover} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div>
            <label className="label-text">Objective</label>
            <select
              className="input-field"
              value={objective}
              onChange={(e) => setObjective(e.target.value as OutreachObjective)}
            >
              <option value="job_opportunity">Job Opportunity</option>
              <option value="internship">Internship</option>
              <option value="freelance_project">Freelance Project</option>
              <option value="client_acquisition">Client Acquisition</option>
              <option value="business_collaboration">Business Collaboration</option>
            </select>
          </div>
          <div>
            <label className="label-text">Industry / Keyword</label>
            <input className="input-field" placeholder="Software, Design, AI..." value={industry} onChange={(e) => setIndustry(e.target.value)} />
          </div>
          <div>
            <label className="label-text">Company Type</label>
            <input className="input-field" placeholder="Startup, Remote..." value={companyType} onChange={(e) => setCompanyType(e.target.value)} />
          </div>
          <div>
            <label className="label-text">Location</label>
            <input className="input-field" placeholder="Remote, Europe, US..." value={location} onChange={(e) => setLocation(e.target.value)} />
          </div>
          <div>
            <label className="label-text">Target Role</label>
            <input className="input-field" placeholder="Python, React, Product..." value={role} onChange={(e) => setRole(e.target.value)} />
          </div>
          <div className="flex items-end">
            <Button type="submit" loading={discovering} className="w-full" icon={<Search className="h-4 w-4" />}>
              Discover Real Companies
            </Button>
          </div>
        </form>
      </Card>

      {/* Official Company Website Public Contact Inspector */}
      <Card>
        <div className="flex items-center gap-2 mb-3">
          <Globe className="h-4 w-4 text-indigo-500" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Inspect Official Company Website for Public Contacts
          </h3>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">
          Enter any real company URL to extract official public metadata and any publicly published contact email on their homepage, /contact, or /careers page.
        </p>
        <form onSubmit={handleInspectWebsite} className="grid gap-3 sm:grid-cols-3">
          <input
            className="input-field"
            type="text"
            required
            placeholder="https://company.com"
            value={websiteUrl}
            onChange={(e) => setWebsiteUrl(e.target.value)}
          />
          <input
            className="input-field"
            type="text"
            placeholder="Company Name (optional)"
            value={websiteCompanyName}
            onChange={(e) => setWebsiteCompanyName(e.target.value)}
          />
          <Button type="submit" variant="outline" loading={inspecting} icon={<Globe className="h-4 w-4" />}>
            Inspect Public Pages
          </Button>
        </form>
      </Card>

      {/* Manual Authorized Contact Import */}
      {showImport && (
        <Card className="border-indigo-200 dark:border-indigo-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
            Import User-Provided Authorized Contact
          </h3>
          <form onSubmit={handleImport} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <input className="input-field" placeholder="Company Name *" required value={impCompany} onChange={(e) => setImpCompany(e.target.value)} />
            <input className="input-field" placeholder="Industry" value={impIndustry} onChange={(e) => setImpIndustry(e.target.value)} />
            <input className="input-field" placeholder="Website URL" value={impWebsite} onChange={(e) => setImpWebsite(e.target.value)} />
            <input className="input-field" placeholder="Source URL (careers/about page)" value={impSourceUrl} onChange={(e) => setImpSourceUrl(e.target.value)} />
            <input className="input-field" placeholder="Contact Name (if public)" value={impContactName} onChange={(e) => setImpContactName(e.target.value)} />
            <input className="input-field" placeholder="Professional Role" value={impRole} onChange={(e) => setImpRole(e.target.value)} />
            <input className="input-field" type="email" placeholder="Public Email (leave blank if none)" value={impEmail} onChange={(e) => setImpEmail(e.target.value)} />
            <Button type="submit" loading={importing} icon={<CheckCircle2 className="h-4 w-4" />}>
              Save Contact
            </Button>
          </form>
        </Card>
      )}

      {/* Discovered Companies List */}
      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
      ) : !companies || companies.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-6 w-6" />}
          title="No companies discovered yet"
          description="Search real hiring companies using the public discovery form above, inspect an official company website, or import your own authorized contacts."
        />
      ) : (
        <div className="grid gap-4">
          {companies.map((company) => (
            <Card key={company.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-slate-900 dark:text-white">{company.name}</h3>
                    {company.industry && <Badge variant="indigo">{company.industry}</Badge>}
                    <Badge variant="neutral">{company.source_name}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {[company.company_type, company.location].filter(Boolean).join(' • ')}
                  </p>
                  {company.opportunity_context && (
                    <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-300">
                      {company.opportunity_context}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-2 text-xs">
                  {company.website && (
                    <a
                      href={company.website}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline"
                    >
                      Website <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {company.source_url && (
                    <a
                      href={company.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-slate-500 hover:underline"
                    >
                      Source <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>

              <div className="divide-y divide-slate-100 dark:divide-slate-800 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/40">
                {company.contacts.map((contact) => (
                  <div key={contact.id} className="flex flex-wrap items-center justify-between gap-3 p-3.5">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-medium text-slate-900 dark:text-white">
                          {contact.full_name || 'Public Team Contact'}
                        </span>
                        <span className="text-xs text-slate-500">• {contact.role || 'General'}</span>
                        <Badge variant={statusVariant(contact.verification_status)}>
                          {contact.verification_status}
                        </Badge>
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-300">
                        Email:{' '}
                        {contact.email ? (
                          <span className="font-mono">{contact.email}</span>
                        ) : (
                          <span className="italic text-amber-600 dark:text-amber-400">
                            Not publicly listed (never fabricated)
                          </span>
                        )}
                      </p>
                      <p className="text-[11px] text-slate-400">{contact.verification_notes}</p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        icon={<ShieldCheck className="h-3.5 w-3.5" />}
                        onClick={() => void handleVerify(contact.id)}
                      >
                        Verify Status
                      </Button>
                      {contact.email && !contact.opted_out && (
                        <>
                          <Button
                            size="sm"
                            icon={<Send className="h-3.5 w-3.5" />}
                            onClick={() => onStartOutreach(contact)}
                          >
                            Personalize Email
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<Ban className="h-3.5 w-3.5 text-rose-500" />}
                            onClick={() => void handleOptOut(contact.email!)}
                            title="Add to Opt-Out Suppression List"
                          >
                            Opt-Out
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
