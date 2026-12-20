# Scheme catalogue: feasibility of automatic ingestion

Checked on 2026-12-20 from the developer PC (plain HTTP with a clear User-Agent, no login, no keys). Rule applied: a source passes only if it is official, machine-readable, needs no account or API key or paid tier (CLAUDE.md), its robots.txt does not forbid the path, and its terms allow this use. Nothing below was guessed; where a fact could not be read it says so.

## Verdict

No source passes. Nothing was built: no model, no command, no beat task, no screens. This stops at step 1 as the request says.

## Sources checked

| Source | URL | Format | Key or account | robots.txt | Terms / licence | Update frequency | Verdict |
|---|---|---|---|---|---|---|---|
| myScheme API (what the myScheme site itself calls) | api.myscheme.gov.in | JSON API | Yes: every call without a key answered 403 "Forbidden" / "Missing Authentication Token". The official route is API Setu, which needs registration, a stated use case and per-developer keys (public search result, not read from the portal itself). | host returns 403 for robots.txt | not published; not read | not stated | DROPPED: needs key and account |
| myScheme site pages | www.myscheme.gov.in | HTML shell | No | `User-agent: *`, `Allow: /`, `Disallow: /404`, sitemap listed | Terms of Use, Copyright Policy and Disclaimer pages exist but are drawn by JavaScript, so their text could not be read over plain HTTP. | not stated | DROPPED: the scheme pages hold no scheme text in the HTML (the page text is only "Something went wrong" and the footer; `__NEXT_DATA__` is empty), and the sitemap lists no scheme pages (38 URLs: about, search, policies). The data only arrives through the keyed API. |
| data.gov.in open data (OGD) | www.data.gov.in, api.data.gov.in | CSV/JSON datasets and API | API: yes, `{"error":"Authorization field missing"}` without a key; the catalogue needs a free account | `User-agent: *` then `Disallow: /` (the whole site) | not read | per dataset | DROPPED: key required and robots.txt forbids all automated access |
| Dept of Agriculture & Farmers Welfare | agriwelfare.gov.in (agriculture.gov.in and dac.gov.in redirect or time out) | JavaScript single page app | No | `Allow: /`; `Disallow: /admin/ /api/ /cicd/ /mafw/ /public/`; sitemap lists 19 scheme pages under /offerings/schemes-services/ | Copyright and Terms pages are JavaScript too, text not read | not stated | DROPPED: every page returns the same 1 KB shell saying "This website needs JavaScript"; the data sits behind /api/, which robots.txt disallows. One path under /api/ did answer 200 with JSON, and was not used because it is disallowed. |
| Maharashtra Agriculture Department | krishi.maharashtra.gov.in | HTML (ASP.NET), Marathi | No | robots.txt answers with an error page, so no rules to read | Disclaimer and Policy links exist, text not read | not stated | DROPPED: the pages are navigation menus (scheme names mixed with staff, tender and land-conservation links). No description, department, benefit or per-scheme page to read; extracting records would mean guessing. |
| MahaDBT | mahadbt.maharashtra.gov.in | HTML menus, login for use | login portal | robots.txt is a 404 (no rules) | not read | not stated | DROPPED: the home page lists mostly scholarship schemes as menu links; no structured scheme data, no benefit text, no machine-readable form |
| Maharashtra state portal | maharashtra.gov.in | HTML | No | 404 (no rules) | not read | not stated | DROPPED: a general department directory, not a scheme catalogue |
| PM-KISAN portal | pmkisan.gov.in | HTML | No | 404 (no rules) | not read | not stated | not examined further: it covers one scheme, which is already hand-verified |
| national portal | www.india.gov.in | JavaScript single page app | No | 200, 126 KB of HTML, no rules read | not read | not stated | not examined further: page content is JavaScript |

## What could not be checked, and why

- The Terms of Use, Copyright Policy and Disclaimer of myScheme and agriwelfare.gov.in are drawn by JavaScript. A plain HTTP fetch returns an empty shell, so their text was not read. They would only matter if a source had otherwise passed.
- Whether API Setu offers a myScheme entry under an open licence was not confirmed. A web search found API Setu's registration rules (account, use case, keys, rate limits) but no public myScheme dataset or open licence.
- Update frequency: none of the sources states one that a plain fetch can read.

## Why nothing else is worth building from this

Rendering JavaScript inside a celery task would need a headless browser (a heavy dependency, against the budget rule) and would still read pages the sites draw only for people. Using the disallowed /api/ paths, or the key the myScheme site embeds in its own scripts, would break robots.txt and the "no key, no account" rule. Parsing the Maharashtra menus would produce scheme names with no verified fields; the rule is never to invent a scheme or any field.

## What would change the answer

Any one of these would let step 2 go ahead:
1. An official bulk file (CSV or JSON) of agriculture schemes with a stated open licence and no key, for example if API Setu or data.gov.in publish one without registration.
2. Written permission and a key from the myScheme or API Setu team. A key is an account, so this needs your decision, because CLAUDE.md forbids it today.
3. A department page that carries the scheme text in its HTML with a robots.txt that allows it.

Until then the five hand-verified schemes stay the only schemes, each read from its source document and cited, as now.

---

# Second pass (2026-12-20): candidate lists

Same test as the first pass, one polite request per host with the User-Agent `AgroverseFeasibilityCheck/0.1 (research)`, no path that a robots.txt disallows was fetched. "Terms unread" means the terms or copyright page is drawn by JavaScript or was not found over plain HTTP; the rule is to DROP those.

## Where the candidates came from

- **Indian-government-API-List** (GitHub, `vikaskyadav/Indian-government-API-List`, README read in full, 80 entries; the repo's own badges link to `ctrlaltvikas/...`, so it was moved or renamed). It lists portals and APIs for identity, finance, transport, agriculture, health, weather, courts, education, energy, telecom. None of the 80 is a scheme catalogue. myScheme itself is not in it.
- **public-apis** (GitHub, README read, sections Government (150 rows) and Open Data (116 rows)). Indian rows: eCourtsIndia (apiKey), India GI Tags, India LGD Index, Indian Mandi Prices, Indian MSP Benchmarks, Indian Pincode, Spatial India (all third-party sites on vercel or private domains, not official, and none about schemes), Open Government India (data.gov.in, apiKey), API Setu. No scheme source.
- **india.gov.in "website api directory"**: the page and every other path I requested on www.india.gov.in (`/my-government/schemes`, `/website-api-directory`, `/website-policies/copyright-policy`, `/robots.txt`) returns the same 126,714 byte JavaScript page; the visible text is the home page navigation only. A web search shows the directory is a list of links to ministry and agency sites (NAPIX, API Setu), not scheme data.
- **A friend's scraping targets**: not provided yet. Asked.

## Results

| Candidate | Source list | Key or account | robots.txt | Terms of use | Scheme text in plain HTML or keyless JSON | Licence | Update frequency | Verdict |
|---|---|---|---|---|---|---|---|---|
| API Setu (apisetu.gov.in) | both lists, india.gov.in | Yes: registration, use case, per-developer keys | none (404) | not read | it is an exchange for KYC, education, employment APIs, not a scheme catalogue | not stated | not stated | DROP: account |
| data.gov.in and api.data.gov.in | both lists | Yes | `Disallow: /` for all | not read | datasets, not a scheme list | not read | per dataset | DROP: key and robots |
| NDAP (ndap.niti.gov.in) | vikas | no key for browsing | `User-agent: *` `Disallow:` (allows everything) | not read | page text is "You need to enable JavaScript to run this app" (108 characters) | not read | not stated | DROP: JavaScript, terms unread, statistics not schemes |
| National Portal of India (www.india.gov.in) | vikas, india.gov.in | no | `/robots.txt` returns the HTML app, no rules | not read, JavaScript | every path is the same JavaScript shell | not read | not stated | DROP: JavaScript, terms unread |
| e-Shram (eshram.gov.in) | vikas | login for services | none (404) | not read | home page is a language chooser (88 characters of text) | not read | not stated | DROP: no scheme text, terms unread |
| Skill India Digital (skillindiadigital.gov.in) | vikas | no | `Disallow: /` for everyone except named search engines | not read | home returned 404 to my request | not read | not stated | DROP: robots forbids |
| PFMS (pfms.nic.in) and e-NAM (www.enam.gov.in) | vikas | accounts for services | not readable | not read | no response from this PC (HTTP 000) | not read | not stated | DROP: unreachable, say so, not guessed |
| Soil Health Card (soilhealth.dac.gov.in) | vikas | no | HTML app answered /robots.txt, no rules | not read | home text is 17 characters | not read | not stated | DROP: JavaScript |
| Jal Jeevan Mission (ejalshakti.gov.in), Swachh Bharat Mission (sbm.gov.in), NABARD (www.nabard.org), PM-KISAN (pmkisan.gov.in) | vikas | no | none (404) on the first three; NABARD answers with its HTML home page | not read | plain HTML, but each is one programme's own portal (progress reports, news, navigation), not a list of schemes with department, level, description and benefit text | not read | not stated | DROP: not a catalogue, terms unread |
| MahaDBT and Maharashtra Agriculture Dept | first pass | login | none | not read | menus only | not read | not stated | DROP (first pass) |
| agriwelfare.gov.in | first pass | no | `/api/` disallowed | not read | JavaScript shell | not read | not stated | DROP (first pass) |
| myScheme | first pass | yes (API Setu) | allowed, but content is JavaScript | not read | no | not read | not stated | DROP (first pass) |
| India GI Tags, LGD, Mandi, MSP, Pincode (public-apis) | public-apis | no | not tested | not tested | not scheme data (geographic indications, area codes, prices, pincodes) | not tested | not tested | OUT OF SCOPE: not schemes; third-party, not official |
| eCourtsIndia | public-apis | apiKey | not tested | not tested | court cases | not tested | not tested | DROP: key, not schemes |
| Other 55+ rows in the vikas list (GST, UIDAI, DigiLocker, transport, health, weather, courts, education, energy, telecom, cyber) | vikas | most need accounts or keys | not tested | not tested | not scheme catalogues | not tested | not tested | OUT OF SCOPE: not scheme sources; not tested |

## Second-pass verdict

No candidate passes. No source has scheme text in plain HTML or open keyless JSON, an allowing robots.txt and readable terms. The build in step 2 is not started: no CatalogueScheme model, no beat task, no screens.

## What I still need

The list of sites the friend scrapes. Each will get the same one-request test (robots.txt, keyless, plain HTML or JSON, terms readable). If a site's own terms forbid scraping or cannot be read, it is dropped even though the friend can scrape it.
