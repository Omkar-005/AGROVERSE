# Device tests (need real hardware; cannot be verified in desktop Chrome)

Record result, device, Android version and date beside each line.

- [ ] Unhinted Devanagari font (Mukta 400/600 subset, `--no-hinting`) on a cheap Android ROM: no clipped matras, no blurry stems at 16px, in Marathi and Hindi.
- [ ] Swipe-to-dismiss on every Sheet (touch drag on the handle) and the hardware Back button closing it without leaving the page.
- [ ] Native date and datetime-local pickers (booking start/end, attendance date, harvest date) open and return a value on Android Chrome and Samsung Internet.
- [ ] Service worker font cache hit: second load in airplane mode renders Mukta from cache (`/sw.js`, fonts cache-first).
- [ ] Leaflet pins (44px) are tappable one-thumb; pinch-zoom works; list fallback shown when tiles fail.
- [ ] Camera capture and client-side compression under 300KB (photo upload screens).
- [ ] Outdoor legibility (sunlight) of ink/muted text on surface colours.
