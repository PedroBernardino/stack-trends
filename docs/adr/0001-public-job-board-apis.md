# 0001. Collect from public job board APIs instead of scraping

- Status: Accepted
- Date: 2026-12-02

## Context

The project needs job postings from many companies, collected daily, without breaking anyone's terms and without a fragile scraper. Many companies publish their openings through an applicant tracking system (ATS) that also exposes a read-only JSON endpoint for the company's own careers page. I checked the three most common ones on 2026-12-02:

| | Greenhouse | Lever | Ashby |
|---|---|---|---|
| Endpoint | `GET boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` | `GET api.lever.co/v0/postings/{site}?mode=json` | `GET api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` |
| Auth for GET | None. The docs say only the application POST needs auth | None. Only the apply POST needs a key | None (the documented example has no key) |
| Pagination | None, one response per board | `skip` and `limit` | None documented |
| Rate limits | "Requests may be rate limited", no numbers | None for GET | None documented |
| robots.txt | Allows the API, disallows `/embed/` | `Allow: /`, `Crawl-delay: 1` | Host returns 401; `jobs.ashbyhq.com` disallows `/api/` on the HTML site only |

Terms: Greenhouse's Master Subscription Agreement and AI Terms, Lever's Terms of Service and Ashby's Customer Terms all bind their customers. I found no clause that restricts third parties from reading published postings. Lever's README says it directly: "all job postings in the `published` state are publicly viewable. These jobs may be scraped by third parties." Lever's HTML job site (`jobs.lever.co`) also sets `Content-Signal: search=yes, ai-train=no, use=reference`.

This is my reading of public documents, not legal advice.

## Decision

- Collect only through the three GET endpoints above. No HTML scraping of job boards, and no LinkedIn or any site whose terms forbid it.
- Be a polite client:
  - User-Agent `stack-trends/<version> (+https://github.com/PedroBernardino/stack-trends)`.
  - Requests to the same host are sequential, at most one per second (Lever's crawl delay, applied to all three).
  - One collection run per day. Retry 429 and 5xx with exponential backoff, honoring `Retry-After`, then give up for that company until the next run.
- Skip Ashby postings with `isListed: false`. The company meant them to be reachable only by direct link.
- Posting text stays in the private database and is used only as input to skill extraction. The public report shows aggregates and links to the original posting, never the text.
- No model is trained or fine-tuned on posting text, and the LLM provider used for extraction must not train on API inputs. That follows the `ai-train=no` signal even though it is set on Lever's HTML site, not on the API.
- Re-check robots.txt and terms before adding a new source, and record it in a new ADR.

## Consequences

- The sample only covers companies on these three ATSs, which skews toward US and European startups and scale-ups. The report has to say that on the page, not only in the README.
- Company board names are not discoverable through the APIs, so the company list is curated by hand.
- None of the APIs publish rate limits, so the one-request-per-second rule is a guess on the safe side. It also sets a floor on run time: 300 companies on the same ATS take at least five minutes.
- A Greenhouse response with `content=true` can be several MB (3.8 MB for one board with 243 jobs). The collector should process one company at a time to stay inside the worker's 256 MB limit.
- The endpoints are undocumented in parts and can change. Collectors are tested against recorded responses, and a board that suddenly returns zero jobs closes nothing and is logged for review, instead of being read as "all jobs closed".
