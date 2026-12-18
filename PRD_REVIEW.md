# F.R.I.D.A.Y. — Codebase vs. PRD Review

**Date:** 18 December 2026
**Reviewer basis:** Source in `src/` and `web_part/`, measured against `PRD.md`.
**Scope:** How much of the envisioned product the current code actually delivers, plus the concrete bugs and risks found in the code that exists.

---

## 1. Executive summary

The PRD describes a **multi-tenant, credit-billed, multi-platform conversational commerce SaaS** with brand onboarding, two admin dashboards, human handover, order tracking, and automatic billing/suspension.

The code is a **single-tenant, single-brand Telegram prototype** that can: classify intent, search a product catalog, answer a follow-up question, create one order, generate a Razorpay link, and mark that order paid from a webhook.

In other words: the **core happy-path of "discover → create order → pay"** exists and roughly works. **Almost none of the SaaS platform** around it (multi-brand, dashboards, billing, escalation, tracking, recovery, multi-platform) is started.

Rough coverage estimate against the "Current Product Requirements" list in PRD §22.1: **~20–25% implemented**, and several of those are partial or buggy.

---

## 2. Requirement coverage map

Legend: ✅ working · 🟡 partial / buggy · ❌ not implemented · 🔴 architectural blocker

| PRD area | Status | Notes |
|---|---|---|
| Multi-brand platform / brand instances | 🔴 ❌ | DB name `"Spes-AI"` is hardcoded everywhere. No `brand_id`, no tenant separation. Single shared catalog/orders/memory. |
| Super Admin dashboard | ❌ | Does not exist. |
| Brand Admin dashboard | 🟡 | Only a **LangSmith** proxy dashboard (`web_part/`) showing LLM run stats — not brand/business management. No auth. |
| Brand onboarding flow (§3) | ❌ | No landing page, login, instance creation, or catalog upload. |
| Conversational product discovery (§4.2) | ✅ | Natural-language → `productQuery` structured output → Mongo query. |
| Product-code search (§4.2) | ✅ | `product_id` path in `get_products`. |
| Product display: image/price/desc (§4.3) | 🟡 | Single-product reply sends image; **multi-product reply sends text only**. `body_html` shown raw (HTML tags). |
| Product availability Yes/No (§4.5) | ❌ | Availability field is never read or shown. PRD says it is mandatory on every display. |
| Catalog pagination "3 then next" (§4.4) | 🟡 | Returns up to 3, but **no "next set"**. Customer cannot page further. |
| In-chat variant selection (§4.6) | ❌ | `variants` exists in state but is only ever set to `{}`. No selection logic. |
| Order creation + order ID (§5.1) | ✅ | `ORD` + 4 hex chars, saved to `Orders`. |
| Multiple unpaid orders (§5.2) | 🟡 | Orders can accumulate in DB, but there is **no "list my orders"** intent and no way to pick one except remembering the ID. |
| Unpaid-order cancellation via chat (§5.4) | 🔴 ❌ | Cancel nodes exist but `cancel_status` is never set `True` by any user input — **the cancel path is dead code**. |
| One-order-at-a-time payment (§5.3) | ✅ | Payment flow handles a single order id. |
| Address persistence / reuse (§6.2) | ❌ | Address is re-requested every time; saved per-order, never looked up for returning customers. |
| Razorpay payment + webhook verify (§6.3) | 🟡 | Works, but webhook **does not verify the Razorpay signature** (security hole) and only handles `payment.captured`. |
| Automatic order confirmation (§6.4) | 🟡 | `payment_bot.send_confirmation_message` exists but is **not called** (import commented out). Customer must re-type "paid" to learn the result. |
| Shipping notifications / order tracking (§7) | ❌ | No "shipped" state, no tracking number, no brand status-update interface, no push to customer. |
| Human escalation + handover (§8) | ❌ | `support_agent.py` is `pass`. No `SUPPORT` intent. Nothing routes to a human. |
| Refund-status enquiry (§9) | ❌ | Not implemented. |
| Customer identity by phone (§10.1) | 🟡 | Identity is the **Telegram user_id**, not phone. `customer_phone=None` into Razorpay. |
| Returning-customer recognition (§10.2) | 🟡 | Only short-term memory doc persists; no reuse of address/profile. |
| Brand product-management interface (§11.2) | ❌ | No add/edit/price/image/availability UI. |
| Conversation monitoring dashboard (§12.1) | ❌ | Not implemented. |
| Token/credit/memory usage view (§12.2) | 🟡 | LangSmith dashboard shows tokens/latency/cost globally, not per brand, not credits. |
| Business analytics + data export (§12.3–12.4) | ❌ | Not implemented. |
| Prepaid credit billing (§14) | ❌ | No credits, consumption metering, low-credit alert, or auto-suspension. |
| Conversation recovery after suspension (§15) | ❌ | No suspension concept, so nothing to recover. |
| Marketing / promotional messaging (§16) | ❌ | Not implemented. |
| Multi-platform (WhatsApp/IG) (§17) | ❌ | Telegram-only, tightly coupled in `bot.py`. No channel abstraction. |
| Near-instant response (§18.1) | ❌ | Still on free OpenRouter model + multiple LLM calls; ~10s unaddressed. |
| 24/7 availability (§18.2) | 🟡 | Polling bot; no process supervision/HA; in-memory flow state lost on restart. |
| English only (§20) | ✅ | Matches current scope. |

---

## 3. Architectural blockers (fix these before feature work)

### 3.1 No multi-tenancy — this is the biggest gap
The entire product is a **multi-brand SaaS**, but the code has no concept of a brand:

- `get_collection("Spes-AI", ...)` hardcodes one database. Every brand would share one `products`, `Orders`, and `short-term-memory` collection.
- There is no `brand_id` on any document, no per-brand bot token routing, no tenant isolation on reads/writes.
- One Telegram bot token in one `.env`; the PRD needs one deployed instance per brand.

**Implication:** nearly every other PRD feature (dashboards, billing, catalog management, analytics, data export) depends on a tenant key that does not exist yet. This should be decided and introduced first, because retrofitting a tenant key into every query later is far more expensive. (Note PRD §22.3 lists the product/order/admin data separation as an *unanswered decision* — so this needs your input, see §6.)

### 3.2 Volatile flow state (`InMemorySaver`)
Both `buy_agent` and `payment_agent` compile with `InMemorySaver()`. A bot restart loses all paused graphs, while the `*_flow_active` flags in Mongo survive. A returning customer is then flagged "mid-flow" against a graph state that no longer exists:
- `buy_response`: resume throws → caught → flag cleared → user sees an error. Recoverable but ugly.
- `pay_response`: the `except` branch **re-invokes the graph fresh** (not a resume) and swallows the original error — unpredictable behaviour.

A durable checkpointer (e.g. Mongo/SQLite-backed) is required for the "24/7" and "conversation recovery" requirements.

### 3.3 Channel coupling
`bot.py` speaks Telegram directly (`reply_photo`/`reply_text`, `update.effective_user.id`). The 2/1-length list "response contract" is Telegram-shaped. Supporting WhatsApp/Instagram needs a channel-adapter layer between the agents and the messenger SDK.

---

## 4. Concrete bugs & risks in existing code

Ordered roughly by severity.

1. **Webhook has no signature verification — critical security hole.**
   `web_part/webhook.py` accepts any POST to `/razorpay/webhook` and sets `payment_status = 1` for whatever `order_id` is in the body. Anyone who learns the URL can mark any order paid. Razorpay sends an `X-Razorpay-Signature` header that must be verified against the webhook secret (`razorpay.Utility.verify_webhook_signature`). It also runs `debug=True` and CORS `*` — unsafe for production.

2. **Order cancellation is dead code.**
   In both graphs `init_state` sets `cancel_status = False`, and no node or user input ever sets it `True`. `cancel_router` therefore always returns `"continue"`. The customer cannot cancel an unpaid order through chat (PRD §5.4), despite the nodes existing.

3. **Automatic order confirmation never fires.**
   The webhook only updates the DB; the import of `send_confirmation_message` is commented out and it is never called. So after a real payment the customer gets **nothing** unless they happen to type "paid" again. The webhook also has no reference to the customer's Telegram chat id to push a message (it isn't stored on the order).

4. **Payment success depends on the user re-messaging.**
   `payment_agent` confirms only when the user types something *after* paying and the DB already shows `payment_status == 1`. There is a race (user types "paid" before the webhook lands → false "payment not received"), and no retry/poll.

5. **`pay_response` error handling hides errors (violates project style rule).**
   On exception it does `result = pay_graph.invoke(state, ...)` again inside `except` with no logging — a second failure is unhandled and the root cause is lost.

6. **`follow_up` can `KeyError`.**
   `prod_id = memory["prod_id"]` assumes the key exists; a user with memory but no `prod_id` crashes. Also a brand-new user is seeded with a hardcoded `prod_id = "c5"`, an arbitrary magic value.

7. **No escape from an active flow.**
   While `pay_flow_active`/`buy_flow_active` is set, every message is force-resumed into the paused graph — the user can't browse, ask, or switch intent. With cancel dead (bug 2), a confused user can get stuck.

8. **`get_collection` opens a new `MongoClient` on every call.**
   Called per message and per node. This defeats connection pooling and adds latency — relevant to the §18.1 "near-instant" goal.

9. **Multi-product replies drop images and show raw HTML.**
   `final_prods` only attaches an image when exactly one product is returned; the 3-product list is a plain text blob and renders `body_html` with its HTML tags.

10. **Intent surface is too small for the PRD conversation.**
    The `Intent` enum has only `get_products / follow_up / buy_product / payment`. There is no intent for *list orders, cancel order, track order, talk to a human, change address, refund status* — so those PRD journeys are simply unreachable, regardless of backend support.

---

## 5. What genuinely works today

Credit where due — the spine is there:

- Telegram entry point and typing indicator.
- Supervisor intent classification via structured output (`productQuery`).
- Catalog search by text/price/`prod_id` with "trending" sort and a 3-item cap.
- Single follow-up Q&A grounded in the selected product.
- Order creation with a generated order id.
- Razorpay payment-link generation and a webhook that flips `payment_status`.
- Payment confirmation that trusts the DB, not the user's claim (good design intent).
- LangSmith tracing throughout, with a stats dashboard.

---

## 6. Open decisions the PRD itself flags (need your input)

These are from PRD §22.3 and block clean implementation:

1. **Tenant data model** — one DB per brand, or one DB with a `brand_id` on every doc? (Affects every query and the dashboards.)
2. **Deployment / bot connection** — how each brand's Telegram (later WhatsApp/IG) bot token is provisioned and routed to the right tenant.
3. **Cross-brand customer identity** — shared customer across brands, or isolated per brand?
4. **Escalation trigger set** — what exactly hands a conversation to a human.
5. **Brand-owned delivery tracking integration** — mechanism undefined.

I did not assume answers to these.

---

## 7. Recommended sequence

**Phase 0 — make the prototype safe & solid (small, high value)**
1. Verify the Razorpay webhook signature; turn off `debug`; tighten CORS. *(bug 1)*
2. Push order confirmation from the webhook (store `chat_id` on the order, call `send_confirmation_message`). *(bugs 3, 4)*
3. Fix `pay_response` error handling; guard `follow_up` against missing `prod_id`. *(bugs 5, 6)*
4. Reuse one `MongoClient`. *(bug 8)*

**Phase 1 — close the core-commerce gaps users will hit first**
5. Wire real cancellation and a "list my orders" / "my cart" intent. *(bugs 2, 7, 10)*
6. Show availability on every product; fix multi-product images/HTML; add "show next" pagination. *(§4.3–4.5)*
7. Persist and reuse customer address; move identity toward phone number. *(§6.2, §10)*

**Phase 2 — the SaaS platform (the big build)**
8. Decide the tenant model (§6.1) and introduce `brand_id` everywhere. *(blocker 3.1)*
9. Durable LangGraph checkpointer. *(blocker 3.2)*
10. Brand Admin dashboard + product-management interface + auth.
11. Credit metering, low-credit alerts, auto-suspension, and conversation recovery.
12. Human-handover (replace the `support_agent` stub) and order tracking.
13. Channel-adapter layer, then WhatsApp/Instagram. *(blocker 3.3)*

**Phase 3 — Super Admin, analytics, exports, marketing, latency work.**

---

## 8. One-line verdict

The code is a **working single-brand Telegram shopping-bot demo**, not yet the multi-tenant SaaS the PRD describes. The fastest path to value is to **harden the existing payment loop (Phase 0), close the obvious customer-facing gaps (Phase 1), then commit to the tenant model**, since everything in the platform layer hangs off that one decision.
