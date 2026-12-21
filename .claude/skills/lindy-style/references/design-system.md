# Design system reference (measured from lindy.ai, Dec 2026)

## Tokens

```css
:root{
  --cream:#FCFAF5;          /* page background */
  --paper-2:#FBF5EA;        /* alt warm band (sections like the card grid sit on this) */
  --ink:#0F1E2E;            /* text, primary buttons, night panel base */
  --ink-2:#2E3B48;          /* secondary dark text */
  --muted:#645E57;          /* body/lead copy */
  --line:rgba(15,30,46,.10);/* hairlines */
  --gold-1:#F7B844; --gold-2:#C68809;   /* accent gradient (top → bottom) */
  --blue:#1E63D6; --green:#2F9E55;      /* mockup-only semantic colours */
  --moon:#F3EEE4;
  --serif:"Newsreader","STK Bureau Serif",Georgia,serif;  /* Lindy uses STK Bureau Serif (commercial) */
  --sans:"Inter",ui-sans-serif,system-ui,-apple-system,sans-serif;
  --wrap:1280px;
  --gut:clamp(16px,4vw,64px);
  --sec-y:clamp(72px,7vw,104px);
  --head-gap:48px;
  --h1:clamp(48px,6.2vw,88px);
  --h2:clamp(36px,4.2vw,60px);
  --h3:clamp(22px,2vw,28px);
  --lead:clamp(17px,1.35vw,19px);
  --body:15.5px;
  --lift:0 0 0 1px rgba(118,108,96,.10),0 1px 1px rgba(118,108,96,.07),0 2px 5px rgba(118,108,96,.05),
         0 14px 34px -10px rgba(80,60,30,.18),0 40px 80px -30px rgba(70,45,10,.32);
}
```

## Typography

| Role | Font | Size | Weight | Line-height | Tracking | Colour |
|---|---|---|---|---|---|---|
| h1 | serif | ~72px desktop | 400 | 0.95 | -0.035em | ink; line 2 gold gradient via `background-clip:text` |
| h2 | serif | ~44–60px | 400 | 1.04 | -0.03em | ink |
| h3 (card title) | serif | 24px | 400 | 1.1 | -0.03em | ink |
| lead | Inter | 17–19px | 400 | 1.5 | normal | muted |
| body | Inter | 15.5px | 400 | 1.55 | normal | muted |
| nav / small UI | Inter | 14–14.5px | 400 (links) / 500 (buttons) | 1.5 | normal | ink |
| "references" aside | serif italic | 22px | 400 | — | — | ink-2 |

Gold headline span: `background:linear-gradient(var(--gold-1),var(--gold-2)); -webkit-background-clip:text; color:transparent;`

## Components

**Nav** — fixed, centered, max 1240px, pill (`999px`), `background:rgba(252,250,245,.82)`,
`backdrop-filter:blur(14px) saturate(1.4)`, `box-shadow:0 0 0 1px rgba(15,30,46,.1),0 8px 24px -12px rgba(15,30,46,.2)`,
padding `0 8px 0 20px`, height ~52px. At top of page it can be transparent (no ring), gaining the glass once scrolled.

**Primary button** — ink bg, cream (`#FCFAF5`) text, Inter 500, pill. Small: 14px, height 40px, padding 0 18px.
Large hero: 18px, height 60px, padding 0 46px, with "→". Shadow:
`inset 0 1px 0 rgba(255,255,255,.16), 0 1px 1px rgba(15,30,46,.2), 0 14px 28px -12px rgba(15,30,46,.55)`.
Hover: translateY(-1px) and slightly lighter bg (`#1b2e44`).

**Text button** — transparent, ink, pill, padding 0 12px.

**Trust row** — 13px Inter 500: gold 6px dot, "• separated" proof points, then a rating chip
(small round brand mark + 5 gold stars + "4.9 stars" at 11px muted).

**Card (feature/role)** — white, radius 18px, padding 6px (stage) + 16px text area,
shadow `0 0 0 1px rgba(15,30,46,.06), 0 12px 32px -20px rgba(60,40,10,.35)`.
Stage: radius 14px, height ~170px, overflow hidden, pastel gradient. Pastel stages:
- butter `linear-gradient(160deg,#F8E7A8,#F1D27A)`
- peach `linear-gradient(160deg,#F7D9B8,#EFC29A)`
- sky `linear-gradient(160deg,#CFE0F2,#B7CDE8)`
- blush `linear-gradient(160deg,#F2D3CC,#E7B9B0)`
- sage `linear-gradient(160deg,#D9E4CF,#C3D4B6)`
- sand `linear-gradient(160deg,#EDE1CF,#DCCBB0)`
Inside the stage, a white mini-card (radius 14px, padding 12–14px, 13px Inter, shadow
`0 12px 30px -16px rgba(40,28,10,.4)`) offset so it bleeds off the right edge. Bottom-left of the stage: an
"app chips" pill (white .9, tiny coloured squares/icons + "+ more", 11px).
The "anything else" tile: transparent bg, `1px dashed rgba(198,136,9,.35)`, faint gold wash, glyph + h3 + copy.

**Mockup recipes** (pick per feature):
- *Ledger list*: title row ("Overdue · Monday"), 2 rows of name + amount + status chip (green "Paid", gold "2nd reminder").
- *Inbox*: "New leads" + rows with name, "just now", blue chip "Call booked".
- *Report*: "Weekly report · Friday", big serif number + label + green "+18%", second number + red/blue "−6%".
- *Message*: brand icon + "draft" label, 3 lines of serif-ish text.
- *Activity log*: stacked white pills, 13px, each with a tiny icon: "Looked up X · 40 people", "Deal created · $12K".
- *Chat bubble*: radius `18px 18px 5px 18px` (sent) / `18px 18px 18px 5px` (received); typing dots in an ink pill.

Status chips: pill, 11px 600, e.g. green text `#1F6B34` on `#E3F2E5`; gold text `#7A4E04` on `#FDF3D7`;
blue text `#1D55B8` on `#E4EEFD`.

**Phone frame** — `rgba(252,250,245,.92)`, radius 30px, padding 18px 16px,
shadow `0 0 0 1px rgba(255,255,255,.6), 0 30px 70px -24px rgba(40,28,10,.5)`, ~330px wide, sitting
on a full-bleed rounded (24px) panel with a blurred warm photo or a sunset gradient
(`radial-gradient` peach/gold/rose with `filter:blur`).

**Pricing card** — white, radius 18px, padding 24px, shadow
`0 0 0 1px rgba(15,30,46,.06), 0 12px 32px -20px rgba(60,40,10,.35)`. Featured: replace ring with
`0 0 0 2px var(--gold-2)`. Structure: plan name (Inter 600) · one-line pitch (muted) · price in serif ~48px
+ "/mo" small muted · feature list with small check marks · full-width pill button (featured = ink, others = white with ring).

**Steps** — 3 columns; each a big serif numeral in a 44px cream circle with hairline ring, h3, short copy.

**Testimonial** — white card 18px radius, serif quote ~20px ink, then 36px round avatar + name (Inter 600 14px) + role (muted 13px).

**FAQ** — `<details>` rows, `border-bottom:1px solid var(--line)`, summary Inter 500 17px ink with a + that rotates 45° when open, answer muted 15.5px. Centered column max 760px.

**Night CTA** — section with `border-radius:24px 24px 0 0`, padding ~120px 24px, cream text `#FFFDF6`, background:
`radial-gradient(80% 60% at 50% 115%, rgba(247,184,68,.5), rgba(247,184,68,0) 70%), linear-gradient(#0B1622 0, #12233A 55%, #1F3043 100%)`.
Optionally scatter a few tiny star dots (1–2px cream, low opacity). CTA button inverted: cream bg, ink text.

**Footer** — cream, ink links 14px, muted column headers 13px, hairline top, small round compliance badges.

## Motion

- Reveal on scroll: fade + 16px rise, 700ms `cubic-bezier(.2,.7,.2,1)`, stagger children ~60ms.
- Mockup items can step in sequentially (`.on` class added on a timer) to tell the story.
- Buttons lift 1px on hover. Nothing bounces or spins. Disable all of it under `prefers-reduced-motion`.

## Voice

- First person if the product is an agent/assistant ("I answer every lead in minutes."), otherwise direct second person.
- Headlines: 3–8 words, sentence case, end with a period. Section heads read like promises: "I work in the tools you already use." "Questions people ask me."
- Proof in the trust row is concrete and short: "$50 in free credits • Set up in 2 minutes".