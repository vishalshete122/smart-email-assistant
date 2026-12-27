import React, { useEffect, useState } from 'react';
import { FileText, Save, Upload } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { api } from '../services/api';
import type { ProfileObjective, UserProfile } from '../types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Skeleton } from '../components/ui/Skeleton';

const OBJECTIVES: { value: ProfileObjective; label: string }[] = [
  { value: 'find_job', label: 'Find a job' },
  { value: 'find_freelance_clients', label: 'Find freelance clients' },
  { value: 'find_internships', label: 'Find internships' },
  { value: 'business_networking', label: 'Business networking' },
  { value: 'other_professional_outreach', label: 'Other professional outreach' },
];

export const ProfilePage: React.FC = () => {
  const { refreshUser } = useAuth();
  const { notify } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [profile, setProfile] = useState<UserProfile | null>(null);

  const [fullName, setFullName] = useState('');
  const [headline, setHeadline] = useState('');
  const [skillsText, setSkillsText] = useState('');
  const [experience, setExperience] = useState('');
  const [education, setEducation] = useState('');
  const [domain, setDomain] = useState('');
  const [rolesText, setRolesText] = useState('');
  const [servicesText, setServicesText] = useState('');
  const [portfolioUrl, setPortfolioUrl] = useState('');
  const [linkedinUrl, setLinkedinUrl] = useState('');
  const [objective, setObjective] = useState<ProfileObjective>('find_job');

  const hydrate = (data: UserProfile) => {
    setProfile(data);
    setFullName(data.full_name);
    setHeadline(data.headline);
    setSkillsText(data.skills.join(', '));
    setExperience(data.experience);
    setEducation(data.education);
    setDomain(data.professional_domain);
    setRolesText(data.target_job_roles.join(', '));
    setServicesText(data.freelance_services.join(', '));
    setPortfolioUrl(data.portfolio_url);
    setLinkedinUrl(data.linkedin_url);
    setObjective(data.objective);
  };

  useEffect(() => {
    api
      .getProfile()
      .then(hydrate)
      .catch((err) => notify('Failed to load profile', 'error', err instanceof Error ? err.message : ''))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const splitCsv = (val: string) =>
    val
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateProfile({
        full_name: fullName.trim(),
        headline,
        skills: splitCsv(skillsText),
        experience,
        education,
        professional_domain: domain,
        target_job_roles: splitCsv(rolesText),
        freelance_services: splitCsv(servicesText),
        portfolio_url: portfolioUrl,
        linkedin_url: linkedinUrl,
        objective,
      });
      hydrate(updated);
      await refreshUser();
      notify('Profile saved', 'success', 'AI outreach and reply personalization will use your updated profile.');
    } catch (err) {
      notify('Save failed', 'error', err instanceof Error ? err.message : 'Unable to save profile');
    } finally {
      setSaving(false);
    }
  };

  const handleResumeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const updated = await api.uploadResume(file);
      hydrate(updated);
      notify('Resume uploaded', 'success', `Attached ${updated.resume_filename}`);
    } catch (err) {
      notify('Upload failed', 'error', err instanceof Error ? err.message : 'Unable to upload resume');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  if (loading) {
    return (
      <Card className="space-y-4">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-28 w-full" />
      </Card>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Professional Profile</h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Your profile powers personalized AI cold emails and context-aware professional replies without fabricating claims.
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        <Card className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Full Name</label>
              <input className="input-field" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            </div>
            <div>
              <label className="label-text">Email (Account)</label>
              <input className="input-field opacity-70" value={profile?.email || ''} disabled />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Professional Headline</label>
              <input
                className="input-field"
                placeholder="e.g. Full-Stack Python & React Engineer"
                value={headline}
                onChange={(e) => setHeadline(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Primary Objective</label>
              <select
                className="input-field"
                value={objective}
                onChange={(e) => setObjective(e.target.value as ProfileObjective)}
              >
                {OBJECTIVES.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Professional Domain</label>
              <input
                className="input-field"
                placeholder="e.g. Software Engineering, Product Design, FinTech"
                value={domain}
                onChange={(e) => setDomain(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Skills (comma-separated)</label>
              <input
                className="input-field"
                placeholder="Python, FastAPI, React, TypeScript, SQL"
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Target Job Roles (comma-separated)</label>
              <input
                className="input-field"
                placeholder="Full-Stack Engineer, AI Engineer, Product Intern"
                value={rolesText}
                onChange={(e) => setRolesText(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">Freelance Services (comma-separated)</label>
              <input
                className="input-field"
                placeholder="MVP Builds, SaaS Dashboards, AI Automation"
                value={servicesText}
                onChange={(e) => setServicesText(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="label-text">Experience Summary</label>
            <textarea
              className="input-field min-h-[96px]"
              placeholder="Summarize key roles, shipped products, and real outcomes..."
              value={experience}
              onChange={(e) => setExperience(e.target.value)}
            />
          </div>

          <div>
            <label className="label-text">Education</label>
            <textarea
              className="input-field min-h-[72px]"
              placeholder="Degrees, certifications, relevant coursework..."
              value={education}
              onChange={(e) => setEducation(e.target.value)}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Portfolio URL</label>
              <input
                type="url"
                className="input-field"
                placeholder="https://yourportfolio.com"
                value={portfolioUrl}
                onChange={(e) => setPortfolioUrl(e.target.value)}
              />
            </div>
            <div>
              <label className="label-text">LinkedIn URL</label>
              <input
                type="url"
                className="input-field"
                placeholder="https://linkedin.com/in/yourhandle"
                value={linkedinUrl}
                onChange={(e) => setLinkedinUrl(e.target.value)}
              />
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <Button type="submit" loading={saving} icon={<Save className="h-4 w-4" />}>
              Save Profile
            </Button>
          </div>
        </Card>
      </form>

      {/* Resume Upload */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/50 text-indigo-600 dark:text-indigo-400">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Resume Upload</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Accepted formats: PDF, TXT, MD, DOC, DOCX (max 5 MB).
              </p>
            </div>
          </div>
          <label className="cursor-pointer inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-2 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition">
            <Upload className="h-4 w-4" />
            {uploading ? 'Uploading...' : 'Upload Resume'}
            <input
              type="file"
              accept=".pdf,.txt,.md,.doc,.docx"
              className="hidden"
              onChange={(e) => void handleResumeUpload(e)}
              disabled={uploading}
            />
          </label>
        </div>

        {profile?.resume_filename && (
          <div className="mt-4 rounded-xl bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 p-3.5 space-y-1.5">
            <div className="flex items-center gap-2">
              <Badge variant="emerald">Attached</Badge>
              <span className="text-xs font-semibold text-slate-900 dark:text-white">
                {profile.resume_filename}
              </span>
            </div>
            {profile.resume_excerpt && (
              <p className="text-xs text-slate-500 dark:text-slate-400 whitespace-pre-wrap line-clamp-4">
                {profile.resume_excerpt}
              </p>
            )}
          </div>
        )}
      </Card>
    </div>
  );
};
