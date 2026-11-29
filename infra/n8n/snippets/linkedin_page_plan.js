// "LinkedIn Page Plan" Code node (run once for all items).
// LinkedIn's guest search API returns 25 cards per call. The old flow fetched only
// start=0 (25 jobs). Fetch 5 pages -> up to 125 jobs per run.
//
// GEO: location=Zambia is the text filter. For a stricter country filter, open
// https://www.linkedin.com/jobs/search/?location=Zambia in a browser, copy the
// geoId=NNNN value from the address bar and paste it into GEO_ID below.
// (Not hard-coded here because it could not be verified from the build environment.)
const GEO_ID = ''; // e.g. '105xxxxxx'
const PAGE_STARTS = [0, 25, 50, 75, 100];
const BASE = 'https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search';

return PAGE_STARTS.map((start) => ({
  json: {
    start,
    url:
      BASE +
      '?keywords=&location=Zambia' +
      (GEO_ID ? '&geoId=' + encodeURIComponent(GEO_ID) : '') +
      '&start=' + start +
      '&f_TPR=r604800',
  },
}));
