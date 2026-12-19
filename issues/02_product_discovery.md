# Product discovery

Reviewed files: `src/sales_agent.py` (`get_products`, `final_prods`, `agent`) and
`src/dependencies.py` (`productQuery`). Nothing was run; every note comes from reading the code.

Issue numbers use the prefix `PD-` (product discovery) so they do not clash with the
numbers in `01_payment_issues.md`.

## Checklist

- [x] PD-1: Support product-code searches.
- [ ] PD-2: Display product image, name, price, details, product code, and availability.
- [ ] PD-3: Display availability explicitly as available or unavailable.
- [ ] PD-4: Show up to three products initially.
- [ ] PD-5: Allow the customer to request the next set of products.
- [ ] PD-6: Handle empty search results and unavailable products clearly.

## Future scope

- [ ] PD-7: Support natural-language product searches (moved to PRD section 22.2). The partial
  support below is accepted for now.

## Other problems noticed

- [ ] PD-8: After a list of products, a follow-up question answers about the previous product.
- [ ] PD-9: Leftover `print(result)` and unused `state` parameter in `get_products`.
- [ ] PD-10: `follow_up` raises `KeyError` if `prod_id` is missing from memory.

---

## Notes per issue

### PD-1: Product-code searches [done]
`get_products` looks up `prod_id` first and returns early. Already works.

### PD-2: Display image, name, price, details, code, availability [done]
Current state: only the single-product reply (`final_prods`, `len(prods) == 1`) has an image.
The multi-product reply is text only and has no image. Neither reply shows availability.
`body_html` is printed as is, so raw HTML tags may reach the customer.
**Constraint:** `bot.py` accepts a list of length 1 (text) or 2 (caption + photo). Showing an
image per product in a list needs a change to that contract, or one message per product.

### PD-3: Availability as available / unavailable
Current state: nothing in `src/` reads stock or availability (the only match is the
"Product no longer available" message in `buy_agent.py:18`). First check which field the
`products` collection has for this (for example a Shopify-style `available` or inventory field).
**Fix direction:** read that field, show "Available" or "Unavailable" in every reply, and
block buying an unavailable product in `buy_agent`.

### PD-4: Show up to three products initially [done]
`get_products` uses `.limit(3)` sorted by `orders` descending. This works for search by type
and price. Tick it after a manual run confirms three are shown.

### PD-5: Next set of products [no]
Current state: not supported. There is no offset, and the last search is not stored.
**Fix direction:** save the query and an `offset` in `short-term-memory`, add a "show more"
intent (new value in `Intent` and a line in the `productQuery.intent` description), and use
`.skip(offset).limit(3)`. Reset the offset on a new search.

### PD-6: Empty results and unavailable products [done]
Current state: `final_prods` returns "No product found" for zero results. This is plain and
gives the customer no next step. A product code that does not exist gets the same message.
An unavailable product is not handled at all (see PD-3).
**Fix direction:** separate messages for "no match for your search" (suggest a different
keyword or a higher price), "that product code does not exist" and "out of stock".

### PD-7: Natural-language product searches [future scope]
Current state: partly there, accepted for now. The LLM fills `productQuery` (`product_type`,
`max_price`, `product_id`), and `get_products` runs a regex on title, body, tags, type and handle.
Gaps:
- `color` is extracted but never used in the filter.
- The whole `product_type` is one regex, so "red running shoes under 2000" only matches if
  that exact phrase appears in a field. Multi-word queries will often return nothing.
- The text is passed to `$regex` unescaped, so characters like `(` or `*` can raise a Mongo error.
**Fix direction:** split into keywords (or use a Mongo text index), apply `color`, use `re.escape`.

### PD-8: Follow-up after a list answers about the wrong product [no]
`final_prods` with several products does not save `prod_id` to memory, so a follow-up
question after a list answers about the previous product, not one the customer picked.

### PD-9: Leftover debug code in `get_products` [future]
`print(result)` and the unused `state` parameter.

### PD-10: `follow_up` can crash on missing `prod_id` [future]
`follow_up` reads `memory["prod_id"]` directly, which raises `KeyError` if it is missing.
