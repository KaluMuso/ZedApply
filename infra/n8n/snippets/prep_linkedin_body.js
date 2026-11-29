// "Prep LinkedIn Body" Code node (run once for all items).
// Input: one item per fetched LinkedIn guest page ({ data: <html> }).
// Output: one item per page with an LLM request body. Job cards are de-duplicated
// across pages by LinkedIn job id (pages overlap when new jobs are posted mid-run).
const SITE_BASE = 'https://www.linkedin.com';
const NL = String.fromCharCode(10);
const absUrl = (href) => {
  if (!href || href.startsWith('javascript:') || href.startsWith('#') || href.startsWith('mailto:')) return null;
  try {
    if (href.startsWith('http://') || href.startsWith('https://')) return href.split('#')[0];
    if (href.startsWith('/')) return SITE_BASE.replace(/\/$/, '') + href.split('#')[0];
  } catch (e) {}
  return null;
};
const jobIdOf = (block) => {
  let m = block.match(/jobPosting:(\d+)/);
  if (m) return m[1];
  m = block.match(/\/jobs\/view\/[^"'?\s]*?(\d{6,})(?=[?"'\s]|$)/);
  return m ? m[1] : null;
};
const seenIds = new Set();
let dupes = 0;
const prompt = 'Extract ALL real Zambian job listings from the cleaned-text below (not ads, sidebars, navigation, or category labels). Be CONCISE: cap each description at 600 chars; no repeated whitespace or boilerplate. Return ONLY valid JSON: {"jobs":[{"title":"","company":"","location":"","description":"","requirements":[],"skills_required":[],"apply_url":null,"source_url":null,"closing_date":null,"posted_at":null}]}. posted_at must be ISO YYYY-MM-DD or null (never relative like 9h ago). For each job, set source_url from EXTRACTED_LISTING_LINKS when it matches that job (full per-job URL only; never the site homepage). Normalize locations to Zambian cities (leave null if unclear). Skip expired or non-Zambia roles. Return {"jobs":[]} ONLY if there are literally zero job postings.';

const out = [];
for (const item of $input.all()) {
  const rawPage = String((item.json && item.json.data) || '');
  const cards = rawPage.match(/<li[\s\S]*?<\/li>/gi) || [];
  let raw = rawPage;
  if (cards.length) {
    const fresh = [];
    for (const card of cards) {
      const id = jobIdOf(card);
      if (id && seenIds.has(id)) { dupes++; continue; }
      if (id) seenIds.add(id);
      fresh.push(card);
    }
    if (!fresh.length) continue; // every card on this page was already seen
    raw = fresh.join(NL);
  } else if (rawPage.length < 200) {
    continue; // blocked / rate limited / empty page
  }
  const listingLinks = [];
  const hrefRe = /href\s*=\s*["']([^"']+)["']/gi;
  let hm;
  while ((hm = hrefRe.exec(raw)) !== null && listingLinks.length < 200) {
    const u = absUrl(hm[1]);
    if (!u) continue;
    const low = u.toLowerCase();
    if (low.includes('/job') || low.includes('/vacanc') || low.includes('/career') || low.includes('/position') || low.includes('/opportunit')) {
      if (!listingLinks.includes(u)) listingLinks.push(u);
    }
  }
  const linksBlock = listingLinks.length
    ? NL + NL + 'EXTRACTED_LISTING_LINKS (use the best match as source_url per job):' + NL + listingLinks.join(NL)
    : '';
  const text = raw
    .replace(/<script[\s\S]*?<\/script>/gi, '')
    .replace(/<style[\s\S]*?<\/style>/gi, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/<[^>]+>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .substring(0, 80000);
  const fullPrompt = prompt + linksBlock + NL + NL + 'TEXT:' + NL + text;
  out.push({
    json: {
      geminiBody: {
        contents: [{ parts: [{ text: fullPrompt }] }],
        generationConfig: {
          temperature: 0.1,
          maxOutputTokens: 8192,
          responseMimeType: 'application/json',
          thinkingConfig: { thinkingBudget: 0 }
        }
      },
      extractedLinks: listingLinks,
      siteHost: SITE_BASE.replace(/^https?:\/\//, '').replace(/\/$/, ''),
      cardsOnPage: cards.length,
      duplicatesDroppedSoFar: dupes,
    }
  });
}
if (!out.length) {
  // Nothing usable (blocked / rate limited): keep one empty item so the merge
  // below still receives an input and the run completes with {"jobs":[]}.
  out.push({
    json: {
      geminiBody: { contents: [{ parts: [{ text: prompt + NL + NL + 'TEXT:' + NL }] }] },
      extractedLinks: [],
      siteHost: SITE_BASE.replace(/^https?:\/\//, '').replace(/\/$/, ''),
      cardsOnPage: 0,
      duplicatesDroppedSoFar: dupes,
    }
  });
}
return out;
