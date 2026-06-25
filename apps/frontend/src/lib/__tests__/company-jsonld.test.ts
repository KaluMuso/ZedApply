import { describe, expect, it } from "vitest";
import { buildOrganizationJsonLd } from "../company-jsonld";
import type { CompanyPublic } from "../companies-api";

const sampleCompany: CompanyPublic = {
  id: "c1",
  name: "ZESCO",
  slug: "zesco",
  industry: "Utilities",
  application_method: "Online",
  provinces: ["Lusaka"],
  districts: [],
  employee_count_band: "large",
  raw_employee_count: null,
  linkedin_url: "https://linkedin.com/company/zesco",
  facebook_url: null,
  website: "https://www.zesco.co.zm",
  vacancy_frequency: "Monthly",
  summary: "Zambia's national power utility.",
  logo_storage_path: null,
  is_active: true,
  logo_url: null,
  created_at: null,
  updated_at: null,
};

describe("buildOrganizationJsonLd", () => {
  it("emits Organization schema with name, url, and sameAs", () => {
    const json = buildOrganizationJsonLd(sampleCompany);
    expect(json["@type"]).toBe("Organization");
    expect(json.name).toBe("ZESCO");
    expect(json.url).toBe("https://www.zedapply.com/companies/zesco");
    expect(json.sameAs).toEqual([
      "https://www.zesco.co.zm",
      "https://linkedin.com/company/zesco",
    ]);
  });
});
