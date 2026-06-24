import Link from "next/link";
import type { Job } from "@/lib/api";
import { JobCard } from "@/components/JobCard";
import { btnClass } from "@/lib/cn-ui";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface JobListResponse {
  jobs: Job[];
  total: number;
  page: number;
  pages: number;
}

async function fetchSeoJobs(params: Record<string, string>): Promise<JobListResponse> {
  const query = new URLSearchParams({ page: "1", ...params });
  try {
    const res = await fetch(`${API_BASE}/jobs?${query}`, {
      next: { revalidate: 3600 },
    });
    if (!res.ok) return { jobs: [], total: 0, page: 1, pages: 0 };
    return (await res.json()) as JobListResponse;
  } catch {
    return { jobs: [], total: 0, page: 1, pages: 0 };
  }
}

interface SeoJobsLandingProps {
  title: string;
  description: string;
  jobsUrl: string;
  fetchParams: Record<string, string>;
  relatedLinks: { href: string; label: string }[];
}

export async function SeoJobsLanding({
  title,
  description,
  jobsUrl,
  fetchParams,
  relatedLinks,
}: SeoJobsLandingProps) {
  const data = await fetchSeoJobs(fetchParams);
  const jobs = data.jobs.slice(0, 12);

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: title,
    description,
    url: `https://www.zedapply.com${jobsUrl}`,
    mainEntity: {
      "@type": "ItemList",
      numberOfItems: data.total,
      itemListElement: jobs.map((job, i) => ({
        "@type": "ListItem",
        position: i + 1,
        url: `https://www.zedapply.com/jobs/${job.id}`,
        name: job.title,
      })),
    },
  };

  return (
    <main className="mx-auto max-w-5xl px-4 py-10">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <header className="mb-8 space-y-3">
        <p className="text-sm text-muted-foreground">
          <Link href="/jobs" className="hover:underline">
            All jobs
          </Link>
          {" / "}
          <span>{title}</span>
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
        <p className="max-w-2xl text-muted-foreground">{description}</p>
        <p className="text-sm font-medium">
          {data.total.toLocaleString()} open roles
        </p>
        <Link href={jobsUrl} className={btnClass("primary", "sm")}>
          View all matching jobs
        </Link>
      </header>

      {jobs.length === 0 ? (
        <p className="text-muted-foreground">
          No active listings right now. Check back soon or{" "}
          <Link href="/jobs" className="underline">
            browse all jobs
          </Link>
          .
        </p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {jobs.map((job) => (
            <li key={job.id}>
              <JobCard
                id={job.id}
                title={job.title}
                company={job.company}
                companySlug={job.company_slug}
                location={job.location}
                skills={job.skills}
                closingDate={job.closing_date}
                postedAt={job.posted_at}
                salaryMin={job.salary_min}
                salaryMax={job.salary_max}
                employmentType={job.employment_type}
                workArrangement={job.work_arrangement}
                hybridDaysPerWeek={job.hybrid_days_per_week}
                payFrequency={job.pay_frequency}
              />
            </li>
          ))}
        </ul>
      )}

      {relatedLinks.length > 0 && (
        <nav className="mt-12 border-t pt-8" aria-label="Related job searches">
          <h2 className="mb-4 text-lg font-semibold">Related searches</h2>
          <ul className="flex flex-wrap gap-2">
            {relatedLinks.map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  className="rounded-full border px-3 py-1 text-sm hover:bg-muted"
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </main>
  );
}
