# Design: warm, earthy, trustworthy

Tokens live in `frontend/src/styles/tokens.css`; Tailwind (`tailwind.config.js`) only aliases them. Contrast of every text pairing is asserted by `src/styles/tokens.test.ts` (>= 4.5:1).

| Token | Value | Use |
|---|---|---|
| field | #1F5C3A | primary, headings, white text on it 7.9:1 |
| leaf | #4C9A5B | decoration only, never text |
| wheat | #E0A526 | accent/CTA fill, text on it must be ink (6.8:1) |
| soil | #5A3E2B | text accents, prices |
| cream / paper | #FBF7EE / #FFFFFF | page / cards |
| ink, muted, line | #1E2A22, #5C5A4B, #D9D2BF | text, secondary text, borders |
| sky, chilli | #3A7CA5, #B3392B | info, error |

Type: Mukta 400/600/700 (self-hosted via `@fontsource/mukta`, latin + devanagari subsets), body >= 16px, line-height 1.6. Shape: 14px controls, 18px cards, 48px touch targets. Motion: gentle entry, press state, off under `prefers-reduced-motion`.

Components (`src/components/ui`): Button/LinkButton (primary, accent, secondary, ghost, danger), Card, StatusPill (icon + words + colour), Field, Sheet (bottom sheet / dialog), Toast, Skeleton, EmptyState, ErrorState, Chips, Segmented, Stepper, Icon (inline SVG set), Illustrations (wheat, furrows). Layout: `app/Shell` (bottom tabs on phones, sidebar on desktop), `MarketTabs`, `PinPicker`, `LazyMap`.

Screenshots (mr): `docs/design/before` (desktop width) and `docs/design/after` (360px).
