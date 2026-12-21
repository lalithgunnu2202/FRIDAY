---
name: lindy-style-website
description: Build landing pages and marketing websites in the warm, editorial "Lindy.ai" style — cream paper background, deep navy ink, big soft serif headlines with a gold-gradient second line, pill buttons, floating glass nav, pastel product-mockup cards, and a dark night-sky closing CTA. Use this whenever the user asks for a site/landing page/homepage "like Lindy", "in the Lindy style", or wants a warm, premium, friendly SaaS or AI-product look (cream + navy + gold, serif headings, UI-mockup feature cards), even if they don't name Lindy explicitly.
---

# Lindy-style website

This skill reproduces the *visual language* of lindy.ai — not its brand. The output is a site for the
user's own product/person/project that feels like it came from the same design studio: calm, warm,
editorial, confident, and product-forward.

Read `references/design-system.md` for the exact tokens and component specs (it was measured from the
live site). Start every build from `assets/template.html` — it already implements every pattern below,
so your job is mostly to swap content, drop sections that don't fit, and adapt the mockups.

## What makes the style (keep these, they carry the look)

1. **Paper, ink, gold.** Background `#FCFAF5` (warm cream), text `#0F1E2E` (deep navy, never pure black),
   muted copy `#645E57` (warm grey-brown). Gold `#F7B844 → #C68809` is the only loud colour, used
   sparingly: the second line of the hero headline, the highlighted pricing card ring, a glow in the
   final CTA. Small semantic accents (green `#2F9E55`, blue `#1E63D6`) appear only inside UI mockups.
2. **Serif headlines, sans body.** Headings use a soft editorial serif at weight 400 with tight negative
   tracking (~-3.5% on h1, -3% on h2). Body/UI uses Inter. Lindy uses the commercial "STK Bureau Serif";
   use the free stand-in **Newsreader** (Google Fonts) with Georgia fallback. Never bold the serif —
   the elegance comes from size + tight tracking, not weight.
3. **Short, confident, often first-person copy.** Headlines are one short sentence ending in a period:
   "I take work off your plate." "Start free." If the product is an agent/assistant/person, write in
   first person ("I…"). Otherwise keep the same rhythm in second person. Subheads are 1–2 plain sentences.
4. **Everything is soft and rounded.** Pills (`999px`) for buttons, nav, chips and badges; 18px cards;
   30px for phone/device frames; 24px top corners on the dark final section. Shadows are warm (brown-tinted
   rgba, not grey) and layered — a 1px hairline ring + a long, soft, low-opacity drop.
5. **Show the product, don't describe it.** Feature cards have a pastel gradient "stage" on top
   (butter, peach, sky, blush, sage…) with a small white UI card floating inside — an inbox row, a
   report with two numbers, a CRM log line, a status chip. Build these in HTML/CSS, not images.
6. **Generous, centered rhythm.** Max width 1280px, section padding `clamp(72px,7vw,104px)`, section
   heads centered with a 48px gap before content. Lots of air.
7. **Night-sky ending.** The last section before the footer is a dark navy gradient panel with a gold
   radial glow rising from the bottom, cream text, and one big pill CTA.

## Page structure (default order — drop or reorder to fit the content)

1. Floating pill nav (logo left; text link + dark pill CTA right; becomes frosted glass when scrolled)
2. Hero: centered two-line serif h1 (line 2 gold gradient), lead paragraph, big dark pill CTA with →,
   a trust row (gold dot + short proof points, star rating), then a small italic serif "references" line
   leading into a logo strip
3. Showcase: a full-width rounded panel with a soft blurred photographic/gradient backdrop and a phone
   or app mockup that tells a mini story (message in → action taken → result chips)
4. Feature/role card grid (4 columns desktop) with pastel mockup stages; last tile can be a dashed
   "anything else" card
5. Integrations line / logo chips
6. "How it works" — three numbered steps
7. Testimonials — quote cards with round avatars
8. Pricing — three white cards; the recommended one gets a 2px gold ring
9. FAQ — `<details>` accordion with hairline dividers
10. Night CTA ("Hire me today." style one-liner)
11. Footer — link columns, small legal row, compliance-style badges if relevant

## Workflow

1. Get the content: product name, one-line value prop, 4–8 features, pricing (if any), and whether a
   first-person voice fits. If the user gave little, write plausible placeholder copy in the house voice
   and say so.
2. Copy `assets/template.html`, then replace brand, copy, features, mockups and pricing. Keep the CSS
   variables block intact; only change tokens if the user asks for a different accent colour (then
   swap `--gold-1/--gold-2` and keep everything else).
3. Invent a simple logo: a small inline-SVG glyph + the name in Inter 600. Never use Lindy's logo,
   name, copy, or customer logos — use the user's own, or neutral placeholder names (e.g. "Northwind",
   "Brightline") rendered as grey wordmarks.
4. Adapt each feature card's mockup to what that feature actually does (see the mockup recipes in the
   reference). Rotate pastel stages so adjacent cards differ.
5. Keep it a single self-contained HTML file (Google Fonts link is fine). Include the scroll-reveal
   script from the template but make sure content is visible without JS (`.reveal` only hides once
   `html.js` is set) and respect `prefers-reduced-motion`.
6. Check it responsively: grid collapses 4→2→1, hero h1 scales via clamp, nav collapses CTA-only on
   mobile. Look at it (screenshot if possible) before delivering.
7. Deliver as a published artifact / HTML page per the environment's conventions.

## Pitfalls to avoid

- Pure white page backgrounds or pure black text — kills the warmth.
- Bold serif headlines, ALL-CAPS eyebrows, or heavy borders — this style has almost no uppercase and
  uses shadows/hairlines instead of borders.
- Purple/blue tech gradients or neon glow. The palette is paper + ink + gold.
- Too many gold elements; if more than ~3 things on screen are gold, it stops feeling premium.
- Stock illustration or emoji icons as feature visuals — use the HTML mockup cards.
- Long headlines. If an h2 wraps past two lines at desktop width, cut words.