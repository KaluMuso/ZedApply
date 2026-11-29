import { describe, expect, it } from "vitest";
import {
  buildEmailIntroduction,
  isAggregatorApplyUrl,
  isExternalApplyHref,
  isPromoApplyUrl,
  listingPageSite,
  resolveApplyAction,
  resolveApplyActionOrSupport,
  resolveApplyContactMethods,
  resolveApplyUrl,
} from "@/lib/applyLink";

describe("resolveApplyAction", () => {
  it("apply_link_email_mode_opens_modal_not_mailto", () => {
    const action = resolveApplyAction({
      title: "Supervisor",
      company: "Mika Meats",
      apply_email: "recruitments@mikameats.com",
      apply_source: "description_email",
    });
    expect(action?.label).toBe("Apply");
    expect(action?.href).toBe("#");
    expect(action?.external).toBe(false);
  });

  it("apply_link_url_mode_opens_external", () => {
    const action = resolveApplyAction({
      title: "Analyst",
      apply_url: "https://jobs.example.com/apply",
    });
    expect(action?.label).toBe("Apply on company site");
    expect(action?.href).toBe("https://jobs.example.com/apply");
    expect(action?.external).toBe(true);
  });

  it("resolveApplyUrl_alias_matches_resolveApplyAction", () => {
    const job = {
      title: "Analyst",
      apply_url: "https://jobs.example.com/apply",
    };
    expect(resolveApplyUrl(job)).toEqual(resolveApplyAction(job));
  });

  it("skips_aggregator_apply_url_and_falls_through_to_email", () => {
    const action = resolveApplyAction({
      title: "Clerk",
      apply_url: "https://www.jobwebzambia.com/jobs/123",
      apply_email: "hr@employer.co.zm",
    });
    expect(action?.label).toBe("Apply");
    expect(action?.href).toBe("#");
    expect(isAggregatorApplyUrl("https://jobwebzambia.com/x")).toBe(true);
  });

  it("returns_null_when_no_structured_contact", () => {
    const action = resolveApplyAction({
      title: "Role",
      source_url: "https://aggregator.example/job/1",
    });
    expect(action).toBeNull();
  });

  it("prefers_url_over_email", () => {
    const action = resolveApplyAction({
      title: "Role",
      apply_url: "https://jobs.example.com/apply",
      apply_email: "hr@co.com",
    });
    expect(action?.label).toBe("Apply on company site");
    expect(action?.secondary).toBeUndefined();
  });

  it("phone_contact_uses_modal_apply_affordance", () => {
    const action = resolveApplyAction({
      title: "Driver",
      contact_phone: "0970000000",
    });
    expect(action?.label).toBe("Apply");
    expect(action?.href).toBe("#");
    expect(action?.secondary).toBeUndefined();
  });
});

describe("isExternalApplyHref", () => {
  it("accepts_https_urls_only", () => {
    expect(isExternalApplyHref("https://careers.example.com/apply")).toBe(true);
    expect(isExternalApplyHref("mailto:a@b.com")).toBe(false);
    expect(isExternalApplyHref("#")).toBe(false);
    expect(isExternalApplyHref(null)).toBe(false);
  });
});

describe("buildEmailIntroduction", () => {
  it("includes_role_and_company", () => {
    const intro = buildEmailIntroduction({
      title: "Analyst",
      company: "Acme",
    });
    expect(intro).toContain("Analyst");
    expect(intro).toContain("Acme");
    expect(intro).toContain("ZedApply");
  });
});

describe("resolveApplyContactMethods", () => {
  it("lists_url_email_and_phone_without_duplicating_primary", () => {
    const methods = resolveApplyContactMethods({
      title: "Role",
      apply_url: "https://careers.example.com/apply",
      apply_email: "hr@co.com",
      contact_phone: "0970000000",
    });
    expect(methods.map((m) => m.kind)).toEqual([
      "website",
      "email",
      "phone",
      "whatsapp",
    ]);
    expect(methods.find((m) => m.kind === "email")?.href).toBeUndefined();
    expect(methods.find((m) => m.kind === "email")?.copyValue).toBe("hr@co.com");
  });
});

describe("resolveApplyActionOrSupport", () => {
  it("falls_back_to_support_mail_when_no_contact", () => {
    const action = resolveApplyActionOrSupport({
      title: "Role",
      source_url: "https://aggregator.example/job/1",
    });
    expect(action.label).toBe("Contact Support");
    expect(action.applySource).toBe("source_fallback");
    expect(action.href).toMatch(/^mailto:support@zedapply\.com/);
  });
});

describe("listing page apply (LinkedIn / GoZambiaJobs)", () => {
  it("linkedin_listing_apply_url_gets_apply_on_linkedin_label", () => {
    const action = resolveApplyAction({
      title: "Engineer",
      apply_url: "https://zm.linkedin.com/jobs/view/overhead-line-design-engineer-at-zut-123",
      apply_source: "listing_page",
    });
    expect(action?.label).toBe("Apply on LinkedIn");
    expect(action?.applySource).toBe("listing_page");
    expect(action?.external).toBe(true);
  });

  it("gozambiajobs_listing_page_is_apply_path_when_flagged", () => {
    const url = "https://www.gozambiajobs.com/jobs/804889726-operations-office-administrator";
    const action = resolveApplyAction({
      title: "Administrator",
      apply_url: url,
      apply_source: "listing_page",
    });
    expect(action?.label).toBe("Apply on GoZambiaJobs");
    expect(action?.href).toBe(url);
    const methods = resolveApplyContactMethods({
      title: "Administrator",
      apply_url: url,
      apply_source: "listing_page",
    });
    expect(methods).toHaveLength(1);
    expect(methods[0].label).toBe("Apply on GoZambiaJobs");
  });

  it("promo_apply_url_is_ignored_and_listing_page_used", () => {
    const job = {
      title: "Administrator",
      apply_url: "https://myairtelapp.onelink.me/Dldp/8cqjjdi7",
      source_url: "https://www.gozambiajobs.com/jobs/804889726-operations-office-administrator",
    };
    expect(isPromoApplyUrl(job.apply_url)).toBe(true);
    const action = resolveApplyAction(job);
    expect(action?.label).toBe("Apply on GoZambiaJobs");
    expect(action?.href).toBe(job.source_url);
  });

  it("employer_email_beats_listing_page", () => {
    const action = resolveApplyAction({
      title: "Administrator",
      apply_email: "hr@employer.co.zm",
      source_url: "https://www.gozambiajobs.com/jobs/804889726-operations-office-administrator",
    });
    expect(action?.label).toBe("Apply");
    expect(action?.applySource).not.toBe("listing_page");
  });

  it("board_homepage_is_not_a_listing_page", () => {
    expect(listingPageSite("https://www.gozambiajobs.com/")).toBeNull();
    expect(listingPageSite("https://www.linkedin.com/company/acme")).toBeNull();
    expect(listingPageSite("https://jobwebzambia.com/jobs/12345-x")).toBeNull();
  });
});
