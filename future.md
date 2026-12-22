# Future work

## Features
- add impressions

## Login

- Merchants added with `scripts/add_merchant.py` have no email or password, so they cannot log in.
- There is no limit on repeated password guesses. Add one before the site goes public.
- Logout only removes the cookie from that browser. A copy of the cookie taken earlier still works.

## Dashboard and brand settings

- `web_part/webhook.py` runs with `debug=True` on `0.0.0.0`, which can let anyone who reaches it run code through Flask's debugger. Turn debug off before exposing it.
- `web_part/webhook.py` crashes if a merchant has no `webhook_secret` saved yet.
- `src/bot.py` starts a bot as soon as a token exists, even with no Razorpay keys.
- Nothing stops two brands saving the same bot token, which would make their bots conflict.
- A bot token is only checked for its shape, not with Telegram.
- `src/.env` has lines 14 and 15 that cannot be parsed, so whatever they set is ignored.
- `web_part/.env` defines `MERCHANT_ENCRYPTION_KEY` twice. Delete one so they cannot drift apart.
- Merchants need their webhook URL (`/razorpay/webhook/<brand_id>`) to set up Razorpay. The settings page shows only the path until `WEBHOOK_BASE_URL` is set in `web_part/.env`.
- add smooth animations while shifting navigations.

## Prompts
- Make it clearly know how the product id looks like in chat. 
- 