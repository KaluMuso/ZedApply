// "Merge LinkedIn Pages" Code node (run once for all items).
// Collapses the per-page LLM responses into ONE item shaped { jobs: [...] }, which
// "Normalize and Deduplicate" already understands (parseJobsPayload accepts j.jobs).
const jobs = [];
const seen = new Set();
for (const item of $input.all()) {
  const j = item.json || {};
  let list = null;
  if (Array.isArray(j.jobs)) {
    list = j.jobs;
  } else {
    const text =
      (j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content) ||
      (j.data && j.data.choices && j.data.choices[0] && j.data.choices[0].message && j.data.choices[0].message.content) ||
      null;
    if (text) {
      try {
        const parsed = JSON.parse(String(text).trim());
        list = Array.isArray(parsed) ? parsed : parsed.jobs;
      } catch (e) {
        const m = String(text).match(/\{[\s\S]*"jobs"[\s\S]*\}/);
        if (m) { try { list = JSON.parse(m[0]).jobs; } catch (e2) { list = null; } }
      }
    }
  }
  if (!Array.isArray(list)) continue;
  for (const job of list) {
    const k = ((job.title || '') + '|' + (job.company || '')).toLowerCase().trim();
    if (!k || seen.has(k)) continue;
    seen.add(k);
    jobs.push(job);
  }
}
return [{ json: { jobs } }];
