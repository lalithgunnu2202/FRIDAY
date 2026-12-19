# Payment flow issues

Reviewed files: `src/buy_agent.py`, `src/payment_agent.py`, `src/sales_agent.py` (routing),
`web_part/webhook.py`. Nothing was run; every item comes from reading the code.

Current flow in short:
1. `buy_agent.take_address` creates `ORD` + 4 hex chars, creates a Razorpay payment link, saves the order.
2. User types "I want to pay" -> LLM intent -> `pay_response` -> asks for order id again.
3. `payment_agent` shows the link, user pays, Razorpay calls `webhook.py`, which sets `payment_status = 1`.
4. User types "paid" -> `payment_agent` re-reads `payment_status` from the DB.

Severity: **Critical** = money/security risk, **High** = flow breaks, **Medium** = wrong or fragile behaviour, **Low** = polish.

---

## Critical

### 1. Webhook does not verify the Razorpay signature [solved]
`web_part/webhook.py:20-52` trusts any POST to `/razorpay/webhook`. Razorpay sends an
`X-Razorpay-Signature` header (HMAC of the raw body with the webhook secret) so you can prove
the call is really from Razorpay. It is never checked.
**Impact:** anyone who finds the URL can POST a fake `payment.captured` with a real `order_id`
and get the order marked as paid without paying.
**Fix direction:** read the raw body (`request.get_data()`), verify with
`client.utility.verify_webhook_signature(body, signature, secret)`, return 400 on failure.
Needs a new env var for the webhook secret.

### 2. Webhook runs with `debug=True` on `0.0.0.0` [will change it last]
`webhook.py:55`. The Werkzeug debugger allows running code from the browser if the server is
reachable (and it is meant to be, through a tunnel, for Razorpay).
**Fix direction:** `debug=False`, run behind a real WSGI server (gunicorn/waitress) outside local testing.

### 3. Order ids can collide and silently overwrite another customer's order [solved]
`buy_agent.py:49` makes `ORD` + 4 hex chars = only 65,536 values. `buy_agent.py:56-66` saves with
`update_one(..., upsert=True)` and `$set`, so a collision replaces the address, price and payment
link of an existing order with no error. The collision chance grows quickly with order count
(birthday problem: roughly 50% around 300 orders).
**Fix direction:** longer id (e.g. 5+ hex chars) and `insert_one` (fails on duplicate) with a unique index on `order_id`.

### 4. Any user can look up any order (no ownership check) [solved]
`payment_agent.order_details` (`payment_agent.py:13-26`) finds the order by `order_id` only.
Orders do not store which user created them (the `chat_id` update is commented out at
`payment_agent.py:105-109`). Because ids are short and guessable (issue 3), a user can enter
someone else's id and see their price and payment link.
**Fix direction:** save `user_id` on the order in `take_address`; in `order_details` require
`order["user_id"] == state["user_id"]`.

---

## High

### 5. Entering a wrong order id crashes the payment graph [solved]
`payment_agent.py:19-20`: when the order is not found, the node returns only a message. The
`cancel_router` then sends the graph on to `payment_agent`, which does `state["order_id"]`
(line 71) and `state['price']` -> `KeyError`.
Then `pay_response` (`payment_agent.py:179-181`) catches `Exception`, clears the flag, and
re-invokes the graph a second time inside the `except`. That second call is not protected, so
it can raise up to `bot.py`. The first error is never logged or shown.
**Impact:** a simple typo in the order id gives the user no useful message, and the real error is hidden.
**Fix direction:** route "order not found" to `END` (or back to the order-id prompt) and make
`pay_response` log the error and return a clear message, like `buy_response` does.

### 6. The user is never told when payment succeeds [solved]
The webhook only updates the DB (the `send_confirmation_message` import is commented out at
`webhook.py:5-6`). The customer has to come back and type "paid", and the payment prompt says
so. Nothing links the order to a Telegram chat (issue 4), so a push message is not possible today.
**Fix direction:** store `chat_id` on the order, and have the webhook (or a small notifier) send the Telegram message after a verified capture.

### 7. If payment is not yet captured, the user must restart the whole flow [no]
`payment_agent.py:99-103` replies "try again using the same link" and the graph ends. There is
no way to re-check: the user has to type "I want to pay" again, get classified as `PAYMENT` by
the LLM, and enter the order id again. `user_input` (line 86) is read but never used, so any text counts as "paid".
**Fix direction:** keep the user in the flow (loop back to the `interrupt`) until paid or cancelled; only re-check the DB.

### 8. Cancel path in the payment graph can never run [solved]
`cancel_status` is set to `False` in `init_state` (`payment_agent.py:126`) and nothing in the
files I read sets it to `True`. So `cancel_router` always returns `"continue"` and a user
stuck in the payment flow cannot cancel; every message they type is taken as an order id or as "paid".
**Fix direction:** detect "cancel"/"no" in the user's reply and set `cancel_status`.

### 9. Restarting the bot breaks users who are mid-flow [solved]
Both graphs use `InMemorySaver` (already noted in `CLAUDE.md`). After a restart, Mongo still
says `pay_flow_active=True` / `buy_flow_active=True`, but the paused graph is gone. The next
message is sent as a resume value into an empty thread and either errors or is misread.
For payments this is worse: the user may already have paid through the link.
**Fix direction:** persistent checkpointer (e.g. MongoDB saver), or reset the flags on startup.

---

## Medium

### 10. Customer details sent to Razorpay are fake or empty [no]
`buy_agent.py:51-55` passes `customer_name="Lark-AI"` and `customer_phone=None`, while
`create_payment_link` sets `"notify": {"sms": True}` and `"reminder_enable": True`
(`payment_agent.py:57-61`). The real name and phone the user typed in the address block are
not parsed. With no phone, the SMS and reminders cannot work, and Razorpay records show the wrong customer.
**Fix direction:** parse Name and Phone from the address input (validate at this edge), pass them on; or turn off sms/reminders.

### 11. Amount conversion can be off by one paisa[solved]
`payment_agent.py:45`: `int(amount * 100)` truncates. For example `19.99 * 100` is
`1998.9999...` in floating point, so the link would charge 1998 paise.
**Fix direction:** `int(round(amount * 100))`, or store prices as integer paise.

### 12. Webhook does not check the paid amount or that the order exists[no]
`webhook.py:46-49` sets `payment_status = 1` without comparing `entity["amount"]` to the
order's price, and ignores whether `update_one` matched anything (`matched_count == 0`). It
still returns 200, so Razorpay will not retry and the confirmation is lost without a trace.
**Fix direction:** compare amounts, log/return an error status when no order matched.

### 13. Only `payment.captured` is handled; failures and expiry are invisible [partially solved]
`payment_status` is just 0 or 1. No handling of `payment.failed`, `payment_link.expired`,
`payment_link.cancelled`, or refunds. Also, if the Razorpay account is set to manual capture,
`payment.captured` never fires. Links have no `expire_by`, so an old link stays payable
forever even if the price or product changes.
**Fix direction:** add a status field with named values and an `expire_by` on the link.

### 14. Wrong order-id format shown to the user [solved]
`payment_agent.py:13` asks for `ORD-XXXXXX`, but ids are `ORDXXXX` (no dash, 4 chars). Users
who copy the hint's format will get "Order not found". The order id is also not remembered
after `take_address`, so the user must copy it back by hand.
**Fix direction:** fix the prompt text; save `order_id` in short-term memory in `take_address` and skip the prompt when it exists.

### 15. Payment depends on the LLM guessing the right intent [not needed]
After the address step the bot says to type "I want to pay" (`buy_agent.py:69`). That text
goes through `structured_llm.invoke` in `sales_agent.py:197`. If the LLM labels it differently
(browse, follow-up), the user never reaches payment. The link was already created, so the bot could simply show it.
**Fix direction:** return the payment link directly in the `take_address` reply, or add a button.

### 16. Payment link is created before the order is saved [solved]
`buy_agent.py:50-67`: the Razorpay link is created first, then the order is written. If the
Mongo write fails, there is a live payment link for an order that does not exist, and the
webhook would later update nothing (issue 12). The address is also stored as the raw text
without validation.
**Fix direction:** save the order first (status 0), then create the link and update the order with it.

### 21. Raw exception text is shown to the user [solved]
`pay_response` (`payment_agent.py`, the `except` block) and `buy_response` (`buy_agent.py:183-187`)
return `str(e)` in the reply. Exception text can contain internal details (file paths, DB or
Razorpay error messages).
**Fix direction:** keep `traceback.print_exc()` for the log, but send the user a generic message
such as "Sorry, something went wrong. Please try again."

---

## Low

### 17. Flags are cleared before the work is done
`sales_agent.py:186` and `:193` set the flag to `False` before calling `pay_response` /
`buy_response`, and `order_details` clears both flags again at `payment_agent.py:14` right
after the first reply. They are set back to `True` on the next interrupt, but if anything
fails in between the user falls out of the flow with no message. Clearing flags in three
places makes the state hard to follow.

### 18. Webhook logs the full payload [solved]
`webhook.py:26` prints the whole Razorpay payload (contact, email, card/UPI details Razorpay
includes). That ends up in logs. Log only event type and order id.

### 19. New Mongo connection on every webhook call [solved]
`webhook.py:12-16` creates a `MongoClient` per request. Create it once at module level.

### 20. Stray text in code [solved]
`payment_agent.py:18` has a comment "Bug 3 fix also applied here" and `:25` has "← fetch from DB". These describe the chat/fix, not the code (against your comment rules). Several blocks of commented-out code remain in `payment_agent.py` and `buy_agent.py`.

---

## Suggested order of work
1. Issues 1 and 2 (webhook security) — small change, biggest risk.
2. Issues 3 and 4 (order id and ownership) — touch the same `take_address` / `order_details` code.
3. Issues 5, 7, 8 (payment graph behaviour) — one rewrite of `payment_agent.py`.
4. Issues 6, 9 (notification, persistence) — need a design decision first.
5. The rest.
