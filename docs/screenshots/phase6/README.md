# Phase 6 screenshots (360 px wide, Marathi, 2026-12-11)

Captured in a real Chrome at 360 x 740, device scale 2, from the production build (`npm run build`)
served with an SPA fallback. The API is mocked in the browser with the same shape the route guard
uses, built from `seed_schemes.py` and `questions.py`, so a scheme or question added in Python with
no translation would show as a raw key here too.

Measured on every capture, not eyeballed: `document.documentElement.scrollWidth` is **360** on all
three (no horizontal overflow), every button, link, radio and nav tab is **at least 44 px tall**,
and the page produced **no console error and no page error**.

| File | What it shows |
|---|---|
| schemes-list-360-mr.png | Grouped list: the three groups with their counts, benefit value on PM-KISAN, the coverage line, not-eligible collapsed |
| schemes-list-360-hi.png | The same list in Hindi |
| schemes-list-not-eligible-expanded-360-mr.png | Not-eligible group expanded, showing the failed rule and the numeric gap |
| schemes-list-not-eligible-expanded-360-hi.png | The same, in Hindi |
| scheme-detail-pm-kisan-360-mr.png | PM-KISAN detail: summary, both warnings, per-rule verdicts with clauses, benefits, documents, where to apply, "not known here", source |
| declarations-sheet-360-mr.png | The self-declaration sheet: family-scoped questions, radio options, "skip for now" |

## Five tabs fit

The farmer's bottom nav is now full at five tabs: मुख्यपृष्ठ, बाजार, शेतकाम, अवशेष, योजना. Each
label is on one line at 360 px in Marathi, which was the check recorded as a Phase 6 note. There is
no room for a sixth; `src/lib/roles.ts` says so and `roles.test.ts` asserts the count.

## Two defects these screenshots found

Both are fixed, and both were invisible in the test suite:

1. **Plural forms.** The group headings read "1 योजनांसाठी" (plural) for a count of one. i18next
   prefers a bare key over `_one`/`_other`, so the bare key had to go; `locales.test.ts` now fails
   if a counted heading has a bare key or is missing either plural form, in any language.
2. **An untranslated state name.** The coverage line read "Maharashtra आणि केंद्र". State names
   now go through `states.*`, with the raw name as a deliberate fallback so adding a state to the
   registry can never blank the line.

## Fixture artefacts, not bugs

The mocked data is deliberately exaggerated so one screen exercises many states at once. In the
detail capture the summary pill and the rule list disagree (the fixture assigns summaries in
rotation rather than deriving them), and every rule shows the same clause string. Real data gives
one summary derived from the rules and a different clause per rule. The demo-data banner comes from
the mocked `/auth/me/`.

The full-page captures show page content behind the bottom nav and behind the open sheet: that is
how a full-page screenshot renders fixed and overlay elements, not an overlap on a real phone.

## Open design question (not a defect)

Each rule line carries its source clause as untranslated English ("PM-KISAN Operational Guidelines
4.1(b)(v)"). A citation should not be translated, but five of them on one Marathi card is heavy.
Worth deciding whether to collapse the clauses behind a disclosure before the demo.
