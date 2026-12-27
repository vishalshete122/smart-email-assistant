"""Legitimate public company & contact discovery sources, SSRF-safe website inspection, and honest verification."""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urljoin, urlparse

import httpx

from app.utils.sanitize import is_valid_email_format, strip_html_to_text

logger = logging.getLogger(__name__)

_EMAIL_EXTRACT_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_MAILTO_RE = re.compile(r"mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})", re.I)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_META_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
    re.I,
)
_USER_AGENT = "SmartEmailAssistant/2.0 (Public Business Discovery; +https://localhost)"
_IGNORED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "sentry.io",
    "wixpress.com",
    "cloudflare.com",
    "w3.org",
    "schema.org",
    "gravatar.com",
}


@dataclass
class DiscoveredLead:
    company_name: str
    industry: str
    company_type: str
    location: str
    website: str
    description: str
    opportunity_context: str
    source_name: str
    source_url: str
    contact_name: Optional[str]
    role: str
    email: Optional[str]  # Explicitly None when no public contact email is published
    source_type: str
    verification_status: str
    verification_notes: str
    is_sample_data: bool = False


# ---------------------------------------------------------------------------
# SSRF-Safe Public Website Inspector (extracts ONLY publicly published emails)
# ---------------------------------------------------------------------------

def _is_safe_public_url(url: str) -> tuple[bool, str]:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Invalid URL format."
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "URL must start with http:// or https:// and include a hostname."
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") or host.endswith(".internal"):
        return False, "Private or local network URLs are blocked for security."
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False, "URL resolves to a non-public IP address and is blocked."
    except Exception:
        return False, f"Could not resolve public host '{host}'."
    return True, ""


def _extract_public_emails_from_html(html_text: str, domain_hint: str = "") -> List[str]:
    found: List[str] = []
    for candidate in _MAILTO_RE.findall(html_text) + _EMAIL_EXTRACT_RE.findall(html_text):
        cleaned = candidate.strip().lower().rstrip(".")
        if not is_valid_email_format(cleaned):
            continue
        domain = cleaned.split("@", 1)[1]
        if domain in _IGNORED_EMAIL_DOMAINS or domain.endswith(".png") or domain.endswith(".jpg"):
            continue
        if cleaned not in found:
            found.append(cleaned)
    # Prioritize emails matching the official company domain
    if domain_hint:
        root_hint = domain_hint.lower().removeprefix("www.")
        found.sort(key=lambda e: (0 if e.endswith(f"@{root_hint}") or e.endswith(f".{root_hint}") else 1))
    return found


def inspect_public_company_website(website_url: str, *, company_name: str = "") -> DiscoveredLead:
    """Safely inspects a company's public website & /contact page without ever guessing emails."""
    normalized = website_url.strip()
    if not normalized.startswith(("http://", "https://")):
        normalized = f"https://{normalized}"

    ok, err = _is_safe_public_url(normalized)
    if not ok:
        raise ValueError(err)

    parsed = urlparse(normalized)
    host = (parsed.hostname or "").lower()
    root_domain = host.removeprefix("www.")
    inferred_name = company_name.strip() or root_domain.split(".")[0].replace("-", " ").title()

    pages_to_check = [normalized, urljoin(f"{parsed.scheme}://{host}/", "contact"), urljoin(f"{parsed.scheme}://{host}/", "careers")]
    title = ""
    description = ""
    found_email: Optional[str] = None
    email_source_url = normalized

    with httpx.Client(timeout=8.0, follow_redirects=True, headers={"User-Agent": _USER_AGENT}) as client:
        for idx, target_url in enumerate(pages_to_check):
            try:
                resp = client.get(target_url)
                if resp.status_code != 200 or "text/html" not in (resp.headers.get("content-type") or "").lower():
                    continue
                body = resp.text[:180_000]
                if idx == 0:
                    t_match = _TITLE_RE.search(body)
                    if t_match:
                        title = strip_html_to_text(t_match.group(1))[:160]
                    d_match = _META_DESC_RE.search(body)
                    if d_match:
                        description = strip_html_to_text(d_match.group(1))[:400]
                emails = _extract_public_emails_from_html(body, domain_hint=root_domain)
                if emails:
                    found_email = emails[0]
                    email_source_url = str(resp.url)
                    break
            except Exception:
                continue

    if found_email:
        v_status = "publicly_listed"
        v_notes = f"Publicly listed on {email_source_url}. Deliverability is not SMTP-probed."
    else:
        v_status = "unverified"
        v_notes = (
            f"Inspected {normalized} (and public /contact, /careers pages): no public email address was published. "
            "Smart Email Assistant never guesses or fabricates email addresses."
        )

    return DiscoveredLead(
        company_name=company_name.strip() or (title.split("|")[0].split("-")[0].strip() if title else inferred_name),
        industry="",
        company_type="Public Website",
        location="",
        website=f"{parsed.scheme}://{host}",
        description=description or title or f"Official website for {inferred_name}.",
        opportunity_context=f"Inspected official public pages on {host}.",
        source_name="Official Company Website",
        source_url=email_source_url,
        contact_name=None,
        role="Public Contact" if found_email else "Careers / General Inquiry",
        email=found_email,
        source_type="official_website",
        verification_status=v_status,
        verification_notes=v_notes,
        is_sample_data=False,
    )


# ---------------------------------------------------------------------------
# Live Public Company Discovery via Free Open Public APIs (Remotive + Arbeitnow)
# ---------------------------------------------------------------------------

def _search_remotive_public_api(search_query: str, limit: int = 8) -> List[DiscoveredLead]:
    params: dict = {"limit": max(limit * 2, 12)}
    if search_query.strip():
        params["search"] = search_query.strip()
    leads: List[DiscoveredLead] = []
    seen_companies: set[str] = set()

    with httpx.Client(timeout=10.0, headers={"User-Agent": _USER_AGENT}) as client:
        resp = client.get("https://remotive.com/api/remote-jobs", params=params)
        resp.raise_for_status()
        jobs = resp.json().get("jobs", [])

    for job in jobs:
        comp_name = (job.get("company_name") or "").strip()
        if not comp_name or comp_name.lower() in seen_companies:
            continue
        seen_companies.add(comp_name.lower())

        title = (job.get("title") or "").strip()
        category = (job.get("category") or "Technology").strip()
        location = (job.get("candidate_required_location") or "Remote").strip()
        job_url = (job.get("url") or "").strip()
        raw_desc = job.get("description") or ""
        plain_desc = strip_html_to_text(raw_desc)[:300]

        # Extract ONLY if an email is explicitly published in the public job posting
        emails = _extract_public_emails_from_html(raw_desc)
        public_email = emails[0] if emails else None
        v_status = "publicly_listed" if public_email else "unverified"
        v_notes = (
            f"Email explicitly published in Remotive public job posting ({job_url})."
            if public_email
            else "Real hiring company from Remotive Public API. No direct email published in posting; inspect their official website or add an authorized contact."
        )

        leads.append(
            DiscoveredLead(
                company_name=comp_name,
                industry=category,
                company_type=job.get("job_type", "Remote Hiring Company") or "Hiring Company",
                location=location,
                website="",
                description=plain_desc,
                opportunity_context=f"Active public opening: {title}" if title else "Active public hiring listing",
                source_name="Remotive Public Jobs API",
                source_url=job_url,
                contact_name=None,
                role=f"Hiring Team ({title[:60]})" if title else "Hiring Team",
                email=public_email,
                source_type="public_careers",
                verification_status=v_status,
                verification_notes=v_notes,
                is_sample_data=False,
            )
        )
        if len(leads) >= limit:
            break
    return leads


def _search_arbeitnow_public_api(keywords: List[str], limit: int = 8) -> List[DiscoveredLead]:
    leads: List[DiscoveredLead] = []
    seen_companies: set[str] = set()
    kw_lower = [k.lower() for k in keywords if k.strip()]

    with httpx.Client(timeout=10.0, headers={"User-Agent": _USER_AGENT}) as client:
        resp = client.get("https://www.arbeitnow.com/api/job-board-api")
        resp.raise_for_status()
        jobs = resp.json().get("data", [])

    for job in jobs:
        comp_name = (job.get("company_name") or "").strip()
        if not comp_name or comp_name.lower() in seen_companies:
            continue
        title = (job.get("title") or "").strip()
        tags = job.get("tags") or []
        location = (job.get("location") or ("Remote" if job.get("remote") else "")).strip()
        raw_desc = job.get("description") or ""
        haystack = f"{comp_name} {title} {' '.join(tags)} {location}".lower()

        if kw_lower and not any(k in haystack for k in kw_lower):
            continue

        seen_companies.add(comp_name.lower())
        job_url = (job.get("url") or "").strip()
        plain_desc = strip_html_to_text(raw_desc)[:300]
        emails = _extract_public_emails_from_html(raw_desc)
        public_email = emails[0] if emails else None

        leads.append(
            DiscoveredLead(
                company_name=comp_name,
                industry=", ".join(tags[:2]) if tags else "Technology",
                company_type="Remote" if job.get("remote") else "Public Employer",
                location=location or "Global",
                website="",
                description=plain_desc,
                opportunity_context=f"Active public opening: {title}" if title else "Active public listing",
                source_name="Arbeitnow Public Job Board API",
                source_url=job_url,
                contact_name=None,
                role=f"Hiring Team ({title[:60]})" if title else "Hiring Team",
                email=public_email,
                source_type="public_careers",
                verification_status="publicly_listed" if public_email else "unverified",
                verification_notes=(
                    f"Email explicitly published in public posting ({job_url})."
                    if public_email
                    else "Real company from Arbeitnow Public API. No direct email listed in posting; inspect their official site or apply via source URL."
                ),
                is_sample_data=False,
            )
        )
        if len(leads) >= limit:
            break
    return leads


def discover_public_companies(
    *,
    industry: str = "",
    company_type: str = "",
    location: str = "",
    role: str = "",
    objective: str = "",
    profile_skills: Optional[List[str]] = None,
    profile_roles: Optional[List[str]] = None,
    profile_domain: str = "",
    limit: int = 10,
) -> tuple[List[DiscoveredLead], List[str]]:
    """Discover real companies from legitimate free public APIs matched to the user's criteria & profile."""
    primary_terms = [t.strip() for t in (role, industry, profile_domain) if t and t.strip()]
    if not primary_terms and profile_roles:
        primary_terms.extend([r.strip() for r in profile_roles[:2] if r.strip()])
    if not primary_terms and profile_skills:
        primary_terms.extend([s.strip() for s in profile_skills[:2] if s.strip()])

    query_str = " ".join(primary_terms[:2])
    filter_keywords = [k for k in primary_terms + ([location] if location.strip() else []) if k]

    results: List[DiscoveredLead] = []
    warnings: List[str] = []
    seen_names: set[str] = set()

    try:
        for lead in _search_remotive_public_api(query_str, limit=limit):
            if lead.company_name.lower() not in seen_names:
                seen_names.add(lead.company_name.lower())
                results.append(lead)
    except Exception as exc:
        logger.warning("Remotive public API lookup failed: %s", type(exc).__name__)
        warnings.append(f"Remotive public API unavailable ({type(exc).__name__}).")

    if len(results) < limit:
        try:
            for lead in _search_arbeitnow_public_api(filter_keywords, limit=limit - len(results)):
                if lead.company_name.lower() not in seen_names:
                    seen_names.add(lead.company_name.lower())
                    results.append(lead)
        except Exception as exc:
            logger.warning("Arbeitnow public API lookup failed: %s", type(exc).__name__)
            warnings.append(f"Arbeitnow public API unavailable ({type(exc).__name__}).")

    return results[:limit], warnings


# ---------------------------------------------------------------------------
# Developer-Only Sample Directory (strictly gated behind ALLOW_MOCK_MODE=true)
# ---------------------------------------------------------------------------

SAMPLE_AUTHORIZED_DIRECTORY: List[DiscoveredLead] = [
    DiscoveredLead(
        company_name="Northstar Cloud Labs",
        industry="SaaS & Cloud Infrastructure",
        company_type="Series B Startup",
        location="San Francisco, CA (Remote)",
        website="https://northstarlabs.example.com",
        description="Developer observability and distributed tracing platform for engineering teams.",
        opportunity_context="Public careers page lists Full-Stack Engineer and AI Workflow Engineer openings.",
        source_name="Developer Sample Directory",
        source_url="https://northstarlabs.example.com/careers",
        contact_name="Elena Rostova",
        role="Engineering Recruiting Lead",
        email="careers@northstarlabs.example.com",
        source_type="sample_dataset",
        verification_status="publicly_listed",
        verification_notes="Developer sample entry using RFC 2606 reserved domain.",
        is_sample_data=True,
    ),
    DiscoveredLead(
        company_name="Verve Commerce Studio",
        industry="E-Commerce & Retail Tech",
        company_type="SMB / Growth",
        location="Austin, TX (Hybrid)",
        website="https://vervecommerce.example.com",
        description="Headless storefront and conversion analytics suite for independent brands.",
        opportunity_context="Looking for freelance React, TypeScript, and Python API specialists.",
        source_name="Developer Sample Directory",
        source_url="https://vervecommerce.example.com/partners",
        contact_name="Priya Nair",
        role="Head of Product",
        email="partnerships@vervecommerce.example.com",
        source_type="sample_dataset",
        verification_status="publicly_listed",
        verification_notes="Developer sample entry using RFC 2606 reserved domain.",
        is_sample_data=True,
    ),
    DiscoveredLead(
        company_name="Helios FinTech Systems",
        industry="FinTech",
        company_type="Mid-Market Enterprise",
        location="New York, NY",
        website="https://heliosfintech.example.com",
        description="Automated treasury reconciliation and real-time risk analytics software.",
        opportunity_context="Software engineering internship cohort open on public portal.",
        source_name="Developer Sample Directory",
        source_url="https://heliosfintech.example.com/university",
        contact_name="University Talent Team",
        role="Campus & Internship Recruiting",
        email="internships@heliosfintech.example.com",
        source_type="sample_dataset",
        verification_status="publicly_listed",
        verification_notes="Developer sample entry using RFC 2606 reserved domain.",
        is_sample_data=True,
    ),
    DiscoveredLead(
        company_name="Solstice Health AI",
        industry="HealthTech & AI",
        company_type="Series A Startup",
        location="Boston, MA (Remote)",
        website="https://solsticehealth.example.com",
        description="Clinical documentation automation and compliant care workflow assistant.",
        opportunity_context="Public website uses careers portal without direct email.",
        source_name="Developer Sample Directory",
        source_url="https://solsticehealth.example.com/careers",
        contact_name=None,
        role="Talent Acquisition",
        email=None,
        source_type="sample_dataset",
        verification_status="unverified",
        verification_notes="No public email address published on source page; never fabricated.",
        is_sample_data=True,
    ),
    DiscoveredLead(
        company_name="Cascadia Design Collective",
        industry="Digital Agency & Design",
        company_type="Boutique Agency",
        location="Seattle, WA (Remote)",
        website="https://cascadiadesign.example.com",
        description="Product design and engineering consultancy serving B2B SaaS startups.",
        opportunity_context="Collaborates with freelance frontend engineers and AI integrators.",
        source_name="Developer Sample Directory",
        source_url="https://cascadiadesign.example.com/contact",
        contact_name="Jordan Alvarez",
        role="Managing Partner",
        email="hello@cascadiadesign.example.com",
        source_type="sample_dataset",
        verification_status="publicly_listed",
        verification_notes="Developer sample entry using RFC 2606 reserved domain.",
        is_sample_data=True,
    ),
]


def search_sample_directory(
    *,
    industry: str = "",
    company_type: str = "",
    location: str = "",
    role: str = "",
    objective: str = "",
) -> List[DiscoveredLead]:
    terms = [t.strip().lower() for t in (industry, company_type, location, role) if t and t.strip()]
    if not terms:
        return list(SAMPLE_AUTHORIZED_DIRECTORY)

    scored: List[tuple[int, DiscoveredLead]] = []
    for lead in SAMPLE_AUTHORIZED_DIRECTORY:
        haystack = " ".join(
            [lead.company_name, lead.industry, lead.company_type, lead.location, lead.description, lead.opportunity_context, lead.role]
        ).lower()
        score = sum(1 for term in terms if term in haystack)
        if score > 0:
            scored.append((score, lead))

    if not scored:
        return list(SAMPLE_AUTHORIZED_DIRECTORY)
    scored.sort(key=lambda item: item[0], reverse=True)
    return [lead for _, lead in scored]


def evaluate_contact_verification(
    *,
    email: Optional[str],
    website: str = "",
    source_type: str = "user_upload",
    opted_out: bool = False,
) -> tuple[str, str]:
    """Honest contact verification: checks syntax/domain match without claiming live SMTP deliverability."""
    if opted_out:
        return "opted_out", "Recipient has opted out or is suppressed. Do not send."
    if not email or not email.strip():
        return "unverified", "No public email address available. Never guess or fabricate addresses."
    cleaned = email.strip().lower()
    if not is_valid_email_format(cleaned):
        return "invalid", "Email syntax is invalid."

    domain = cleaned.split("@", 1)[1]
    if domain.endswith(".example.com") or domain.endswith(".example.org"):
        return (
            "publicly_listed" if source_type == "sample_dataset" else "format_checked",
            "RFC 2606 sample domain (testing only, not a deliverable real mailbox).",
        )

    site_lower = (website or "").lower()
    domain_matches_site = bool(domain and site_lower and domain in site_lower)
    if source_type == "user_upload":
        note = "User-provided contact with valid email syntax."
        if domain_matches_site:
            note += " Domain matches company website. Mailbox deliverability not SMTP-verified."
        return "format_checked", note

    if source_type in ("public_careers", "official_website"):
        return (
            "publicly_listed",
            "Format valid and publicly listed on official source URL. Deliverability not SMTP-probed.",
        )

    return "unverified", "Syntax valid, but source ownership is unverified."
