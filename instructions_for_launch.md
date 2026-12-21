# Things to sort out before launch

## Webhook for credit payments
- [ ] Replace the temporary ngrok address
  `https://plunging-choosy-suds.ngrok-free.dev/razorpay/webhook/credits` with a permanent public one,
  set as `CREDITS_WEBHOOK_URL` in `web_part/.env` and in Razorpay.
  If `webhook.py` or ngrok is not running, a paid customer does not get their credits.
- [ ] Credit money goes to the Razorpay account in `web_part/.env` (`TEST_API_KEY`, `TEST_SECRET`).
  Switch to live keys.
- [ ] In that Razorpay account, the credits webhook needs `payment_link.paid` (or `payment.captured`) and `payment.failed`.
- [ ] Turn off `debug=True` in `web_part/webhook.py`, because the server is reachable from the internet.
