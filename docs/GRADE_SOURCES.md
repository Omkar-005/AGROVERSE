# Grade (A / B / C) descriptions: what is and is not sourced

**There is no official source for "A / B / C".** The one-line meanings shown under the Grade dropdown (listing form and requirement form) are the app's own general, plain-language guide. They were written on the product owner's instruction ("keep grade A, B, C only, with a general description") and the UI says so under the list ("not a government grade"). They are not Agmark, FCI or any other standard, and must not be presented as one.

Meanings used (en; mr/hi are in `frontend/src/locales`, key `gradeHelp`):
- A: Best: fresh, clean, even size, no damage or rot.
- B: Good: small marks or mixed sizes, little damage.
- C: Fair: visible marks, damage or uneven size; sells at a lower price.

## What the official standards actually look like (context only, not used for the text)
Agmark standards are notified per crop under the Agricultural Produce (Grading and Marking) Act 1937 and the Fruits and Vegetables Grading and Marking Rules 2004. They name classes per crop (for example Extra / Class I / Class II for table grapes and pomegranate), not A/B/C. Agmark use is voluntary. Seen in a web search on 2026-12-20; the grade tables themselves were NOT read in full, so nothing from them is used.
- Onion: https://wdra.gov.in/documents/d/wdra/onion_agmark
- Pomegranate: https://wdra.gov.in/documents/d/wdra/pomegranate_agmark
- Grapes: https://wdra.gov.in/documents/d/wdra/grapes_agmark
- Fruits and vegetables under Agmark (APEDA): https://apeda.gov.in/sites/default/files/documents/2024-06/F_V_G_M_under_Agmark.doc

Crops covered by official sources: **none** (no mapping from A/B/C to an official class was made). If the owner later wants official class names per crop, that is a model and matching change (requirements match on `min_grade`), recorded as an open option in docs/DECISIONS.md.
