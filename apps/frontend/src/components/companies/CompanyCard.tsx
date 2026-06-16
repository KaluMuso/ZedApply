"use client";

import Link from "next/link";
import { Building2, MapPin, Users } from "lucide-react";
import {
  SIZE_BAND_LABEL,
  type CompanyPublic,
} from "@/lib/companies-api";

interface CompanyCardProps {
  company: CompanyPublic;
}

export default function CompanyCard({ company }: CompanyCardProps) {
  return (
    <Link
      href={`/companies/${company.slug}`}
      className="block rounded-xl border bg-card transition hover:border-foreground/20 hover:shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <div className="flex flex-col gap-3 p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-base sm:text-lg font-semibold text-foreground leading-tight line-clamp-2">
              {company.name}
            </h3>
            {company.industry ? (
              <p className="text-sm text-muted-foreground mt-1 line-clamp-1">
                {company.industry}
              </p>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
          {company.employee_count_band !== "unknown" ? (
            <span className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-foreground/70">
              <Users className="h-3 w-3" />
              {SIZE_BAND_LABEL[company.employee_count_band]}
            </span>
          ) : null}
          {company.provinces && company.provinces.length > 0 ? (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" />
              {company.provinces.length >= 10
                ? "Nationwide"
                : company.provinces.slice(0, 3).join(", ") +
                  (company.provinces.length > 3
                    ? ` +${company.provinces.length - 3}`
                    : "")}
            </span>
          ) : null}
          {company.vacancy_frequency ? (
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3 w-3" />
              {company.vacancy_frequency} hiring
            </span>
          ) : null}
        </div>

        {company.summary ? (
          <p className="text-sm text-foreground/80 line-clamp-3">
            {company.summary}
          </p>
        ) : null}
      </div>
    </Link>
  );
}
