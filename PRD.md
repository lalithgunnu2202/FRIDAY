# F.R.I.D.A.Y.
## Product Requirements Document (PRD)

**Version:** 1.0  
**Date:** 18 December 2026  
**Product Category:** Multi-tenant conversational commerce platform  
**Business Model:** Prepaid credit-based SaaS  
**Initial Target Market:** Small Instagram businesses and D2C brands  
**Status:** Product vision and requirements documentation

---

# 1. Product Overview

## 1.1 What is F.R.I.D.A.Y.?

F.R.I.D.A.Y. is a multi-brand, AI-powered conversational commerce platform that enables businesses to move their e-commerce operations into messaging platforms.

Instead of requiring customers to navigate websites, browse conventional product catalogs, fill out checkout forms, and visit separate payment pages, F.R.I.D.A.Y. allows them to perform their purchasing activities through conversations.

Customers can:
- Discover products using natural-language messages (basic search only for now; full support is future scope, see 22.2).
- Search for products using product codes.
- View product images, prices, descriptions, and availability.
- Explore product catalogs through conversational pagination.
- Select product variants.
- Create orders and maintain multiple unpaid selections.
- Complete purchases and payments.
- Receive order confirmations and shipping notifications.
- Track their orders.
- Communicate with human representatives when required.

F.R.I.D.A.Y. will be offered to multiple brands. Each brand will receive its own branded instance, while the underlying platform is operated and managed centrally.

The platform will initially support Telegram and expand to WhatsApp, Instagram DMs, and other messaging platforms.

## 1.2 Problem Statement

Traditional e-commerce platforms separate product discovery, customer support, and purchasing into different interfaces.

Customers frequently have questions about products, availability, pricing, delivery, and purchasing. They generally need to contact the seller through messages and wait for a human representative to respond.

This creates several problems:

1. Human representatives cannot respond immediately to every customer.
2. Customers may lose interest while waiting for answers.
3. Product discovery and purchasing require navigation across multiple interfaces.
4. Businesses spend considerable time answering repetitive questions.
5. Customer support availability is limited by human working hours.
6. Conversations and purchasing activities are often disconnected.

F.R.I.D.A.Y. aims to bridge this communication gap by enabling customers to complete their e-commerce journey through an AI-powered messaging interface.

## 1.3 Product Vision

Make messaging platforms a complete conversational commerce environment where customers can discover, understand, select, purchase, and track products without navigating conventional e-commerce interfaces.

For businesses, F.R.I.D.A.Y. should reduce customer-support workload, improve purchasing convenience, and provide continuous customer assistance.

---

# 2. Target Users and Roles

F.R.I.D.A.Y. has three primary user categories.

## 2.1 Super Admin

The Super Admin is the platform owner and operator.

Responsibilities and capabilities:

- Access all registered brands and their instances.
- View and manage all deployed bots.
- Open individual brand dashboards.
- Access brand conversations and business information.
- Monitor platform-wide operations.
- Manage brand instances.

The Super Admin should have centralized visibility and control over the platform.

## 2.2 Brand Admin

The Brand Admin is the business or company purchasing F.R.I.D.A.Y.

Responsibilities and capabilities:

- Create and manage its brand instance.
- Upload and maintain product catalogs.
- Manage product information.
- View customer conversations.
- Monitor orders and sales.
- Monitor credit consumption.
- View token and memory usage.
- Monitor individual message costs.
- Receive human-escalation notifications.
- Allow human representatives to handle conversations.
- Update order and shipping statuses.
- Access business analytics.
- Download business data.

Each brand should only have access to its own instance and business information.

## 2.3 End User

The End User is the customer interacting with a brand's chatbot.

Capabilities:

- Search and discover products.
- View product details.
- Check availability.
- Select product variants.
- Create multiple unpaid orders.
- Review existing unpaid orders.
- Cancel unpaid orders.
- Complete payments.
- Receive order notifications.
- Track shipments.
- Contact human representatives.
- Receive brand communications and promotional messages.

Customers should not need to create a separate account or enter their name before starting a conversation.

---

# 3. Brand Onboarding and Instance Creation

## 3.1 Brand Acquisition

The initial customer acquisition process will be handled through direct marketing.

The marketing team will approach potential brands using:

- Email communication.
- Phone calls.
- Product demonstrations.
- Sample instances.
- Evaluation and testing.

After evaluating the product, interested brands can proceed with onboarding.

## 3.2 Brand Onboarding Flow

The intended onboarding process:

1. Brand visits the F.R.I.D.A.Y. landing page.
2. Brand logs into its account.
3. Brand requests the creation of a new instance.
4. Brand provides its brand name and additional requirements.
5. Brand submits its product catalog.
6. Brand makes an initial advance payment.
7. Credits are added to its account.
8. The platform deploys the brand instance.

## 3.3 Brand-Specific Instance

Each brand should receive an independent instance operating under its own brand identity.

The underlying infrastructure and backend are managed by F.R.I.D.A.Y.

The brand's customers should experience the chatbot as an extension of the brand itself.

The brand should also have access to an interactive management interface.

## 3.4 Brand Configuration

The brand should be able to:

- Provide its brand name.
- Submit its product catalog.
- Make changes to its products.
- Specify additional onboarding requirements.

Custom system prompts are excluded from the current scope and may be considered in future upgrades.

## 3.5 Deployment

The exact deployment and messaging-platform connection mechanism is not finalized.

In particular, the approach for connecting a deployed instance to a brand's Telegram bot ID remains undecided.

---

# 4. Customer Conversational Commerce

This is the primary functional component of F.R.I.D.A.Y.

The complete customer purchasing experience should happen inside the messaging conversation.

## 4.1 Starting a Conversation

Customers should be able to message a brand directly.

They should not be required to enter their name manually.

The system should identify customers using their messaging-platform identity, primarily their phone number where available.

## 4.2 Product Discovery

Customers should be able to discover products through natural-language messages.

Examples:

- "Show me some red shirts."
- "Show me some black shoes."
- "I want to see summer collections."
- "Show me product ABC."

F.R.I.D.A.Y. should retrieve relevant products from the brand's product catalog.

Full natural-language search is future scope (see 22.2). The current version keeps the existing partial support: a keyword match on product type and a maximum price. Colour filtering and multi-word queries are not guaranteed to work.

## 4.3 Product Display

When a product is requested, the chatbot should display:

- Product image.
- Product name or identification.
- Product price.
- Product details.
- Product availability (Yes/No).
- Product code, where provided.

The brand determines the product information it supplies.

No fixed mandatory product-field structure is defined in the current product vision.

## 4.4 Catalog Pagination

When customers request multiple products, F.R.I.D.A.Y. should display products in pages.

The initial intended behaviour is:

- Display three products initially.
- Allow customers to request the next set.
- Continue displaying additional products when requested.

Customers should be able to explore the catalog through the conversation.

## 4.5 Product Availability

Product availability must be displayed immediately when a product is shown.

The availability indicator should communicate:

- Yes: Product is available.
- No: Product is unavailable.

Customers can save available products in their orders.

If a product is unavailable, customers can ignore it and choose not to purchase.

## 4.6 Product Variants

Customers should select product variants directly inside the chat.

Examples include size, colour, and other variants applicable to the product.

The complete selection interaction should happen within the messaging conversation.

---

# 5. Cart and Order Management

## 5.1 Order Creation

Selecting a product should create an unpaid order entry.

An order ID should be generated during product selection itself.

Products selected but not yet paid for should be considered items in the customer's cart.

This distinction is important because customers may explore products and make purchasing decisions without paying immediately.

## 5.2 Multiple Unpaid Orders

Customers should be able to maintain multiple unpaid orders simultaneously.

They should be able to:

- View their unpaid orders.
- List all pending selections.
- Identify individual selections using order IDs.
- Refer to a particular order using its order ID.
- Choose which order to proceed with.
- Cancel unpaid orders.

## 5.3 Payment Limitation

The initial implementation will support payment for only one product/order at a time.

When a particular order is successfully paid:

- That order is marked as paid.
- Other unpaid orders remain unchanged.
- Other selections remain available in the customer's account.

Bulk payment for multiple orders is not part of the current requirement.

## 5.4 Order Cancellation

Unpaid orders can be cancelled directly through the chat.

If customers do not cancel them, unpaid orders remain in their account until payment is completed.

Paid-order cancellations must be handled by the brand's human representative.

## 5.5 Order States

The currently defined order states are:

| Order state | Meaning |
|---|---|
| Unpaid | Order created, payment not completed |
| Paid | Payment successfully confirmed |
| Shipped | Brand has updated shipping status |

Additional order states have not been finalized.

## 5.6 Returns and Exchanges

Product return and exchange requests will be handled by the brand's human support team.

F.R.I.D.A.Y. should not independently process these requests in the current scope.

---

# 6. Checkout and Payment Processing

## 6.1 Checkout

The complete checkout process must happen within the messaging conversation.

It includes:

1. Product selection.
2. Variant selection.
3. Address collection or confirmation.
4. Order review.
5. Payment.

Customers should not need to navigate a separate conventional checkout interface.

## 6.2 Address Management

During the first purchase, customers provide their delivery address.

The address should be stored in the database.

For subsequent purchases, the customer should not need to enter the same address again.

The system should retrieve the previously saved address.

## 6.3 Payment Gateway

Razorpay is the currently used payment gateway.

The intended payment confirmation mechanism uses Razorpay webhooks.

Payment status must be updated based on actual payment confirmation rather than the customer's message claiming that payment was completed.

After successful payment confirmation:

- The order is marked as paid.
- The customer receives an order confirmation.

## 6.4 Payment Link Expiry

Expiry of Razorpay payment links is not part of the current scope.

Payment links currently stay valid until they are paid or the order is cancelled. A payment link expiry feature will be added in a future version.

## 6.5 Order Confirmation

Immediately after payment confirmation, the customer receives an order confirmation message.

Intended message:

"Your order has been confirmed. You will receive all the details regarding your order when it gets shipped."

---

# 7. Order Tracking and Shipping Management

Order tracking is a mandatory product requirement.

Although the intended functionality has been discussed, it is not fully implemented in the current application.

## 7.1 Shipping Updates

The brand should have an option to update the shipping status of an order through its management interface.

When the brand updates the order status to shipped:

- The order status changes to shipped.
- The customer automatically receives a shipping notification.

## 7.2 Third-Party Delivery Partners

For brands using third-party delivery partners, the brand should be able to provide the relevant tracking number.

The customer should receive tracking information through the messaging conversation.

## 7.3 Brand-Owned Delivery Systems

For brands managing their own delivery operations, they should be able to integrate their tracking system into the chat experience.

The exact integration mechanism is not yet defined.

## 7.4 Tracking Messages

The intended notification sequence:

**Order confirmed:**

The customer receives an order confirmation.

**Order shipped:**

The customer receives a notification that the product has been shipped, along with the available tracking information.

**Subsequent tracking enquiries:**

Customers should be able to ask where their orders have reached.

---

# 8. Human Support and Conversation Escalation

Human escalation is an important part of the product.

F.R.I.D.A.Y. is intended to automate customer interactions, but it should not attempt to independently resolve every possible issue.

## 8.1 Escalation Conditions

When the bot encounters an issue it cannot resolve, it should offer human assistance.

Examples:

- Missing information.
- Refund-status enquiries that cannot be resolved using available data.
- Critical customer issues.
- Requests explicitly asking for human assistance.
- Paid-order cancellations.
- Product returns and exchanges.

The complete list of escalation conditions is not finalized.

Additional scenarios will be identified through discussions with the marketing team and market research.

## 8.2 Escalation Flow

1. The bot identifies an issue requiring human assistance.
2. The bot informs the customer that the issue is being escalated.
3. Automated conversation handling is temporarily paused.
4. The brand receives an escalation notification.
5. A brand representative takes over the conversation.
6. The customer receives a notification containing the representative's name.
7. The human representative handles the conversation.
8. Once the issue is closed, the bot takes over again.

## 8.3 Human Representative Interface

Brand representatives should be able to:

- View customer conversations.
- Receive escalation notifications.
- Enter an ongoing conversation.
- Respond directly to customers.
- Handle customer issues.
- Close an issue and return control to the bot.

## 8.4 Two-Way Communication

Human representatives should be able to initiate conversations with customers as well as respond to customer-initiated conversations.

The exact controls and interaction policies for this functionality are not finalized.

---

# 9. Refund Status Enquiries

Refund-status checking is a permission-dependent functionality.

The brand may provide access to its refund-related database.

If permission and access are available, F.R.I.D.A.Y. can retrieve refund information and answer the customer.

If the brand does not provide database access, the bot should provide a generic response and offer human escalation.

Example:

"We can help you with your refund enquiry. If your refund is taking longer than expected, I can connect you with our customer support representative. Would you like to escalate this?"

This functionality should not depend on every brand providing access to its internal payment and refund database.

---

# 10. Customer Identity and Information Management

## 10.1 Customer Identification

The customer's phone number is the intended primary identifier.

Customer information and previous purchase data should be stored against the customer's phone number.

## 10.2 Returning Customers

Returning customers should be recognized automatically.

The system should retrieve previously stored customer information, including delivery details.

This avoids repeatedly asking customers for the same information.

## 10.3 Brand-Specific Customer Accounts

Some brands may already have their own customer login systems.

F.R.I.D.A.Y. may support identification through those systems as well.

## 10.4 Cross-Brand Identity

Whether the same customer's information should be shared or recognized across different brands remains unanswered.

This decision will be discussed with the other team members.

Until then, no cross-brand identity or data-sharing behaviour is assumed.

---

# 11. Brand Product Management

## 11.1 Brand-Specific Database

Each brand will have its own database.

The brand's product catalog and related information will be maintained independently.

## 11.2 Interactive Management Interface

Brands should receive an interactive interface to manage their product information.

They should be able to:

- Add products.
- Modify existing products.
- Update product prices.
- Update product images and details.
- Update availability.

When changes are made through the interface, they should immediately reflect in the database and become available to F.R.I.D.A.Y.

## 11.3 Product Information

The brand determines what information it provides for its products.

F.R.I.D.A.Y. should use the information available in the brand's catalog when responding to customers.

---

# 12. Brand Dashboard and Analytics

Every brand should have its own management dashboard.

## 12.1 Conversation Monitoring

The brand should be able to view:

- Customer messages.
- Bot responses.
- Ongoing conversations.
- Previous conversations.
- Human-escalated conversations.

## 12.2 Usage Monitoring

The dashboard should provide visibility into:

- Total tokens consumed.
- Memory usage.
- Credit consumption.
- Credit consumption per message.

## 12.3 Business Monitoring

The brand should be able to monitor:

- Sales information.
- Order information.
- Customer information.
- Overall business performance.

## 12.4 Data Export

Brands should be able to download their stored business data.

This includes customer, order, and sales information.

MongoDB is the currently intended data-storage system.

---

# 13. Super Admin Dashboard

The Super Admin should have a centralized management interface.

The interface should provide visibility into all registered brands and their deployed instances.

The Super Admin should be able to:

- View all brand instances.
- Open individual brand dashboards.
- View conversations across brands.
- Access brand business data.
- Monitor bot operations.
- Manage brand instances.

The Super Admin should have access to the complete operational environment.

---

# 14. Credit-Based Business Model

## 14.1 Pricing Model

F.R.I.D.A.Y. will operate using a prepaid credit-based model.

Brands purchase credits in advance and consume them as they use the platform.

There is currently no requirement for a subscription-based pricing model.

Example credit purchases discussed:

- $10.
- $20.

These are examples, not finalized pricing tiers.

## 14.2 Credit Consumption

Credits will be consumed based on platform usage.

The brand should be able to monitor how much credit is consumed by individual messages and overall operations.

## 14.3 Low-Credit Notifications

When approximately 75–80% of the available credits have been consumed, the brand should receive a notification.

The brand can recharge its account.

## 14.4 Credit Exhaustion

When the brand's credits are completely exhausted:

- Its service is automatically suspended.
- Its chatbot stops responding to incoming customer messages.
- The platform should not send an unexpected failure response that could damage the brand's image.

## 14.5 Service Resumption

After the brand recharges its account, service can resume.

The system should account for customer messages received during the suspension period.

---

# 15. Conversation Recovery After Suspension

This is an intended requirement for handling customer conversations during service interruptions.

## 15.1 Messages During Suspension

Customer messages received during the suspension period should be collected.

These messages should be summarized.

## 15.2 Context Restoration

The summary of messages received during suspension should be fed into the previous conversation context.

The bot should use this information to determine how to continue the interaction.

## 15.3 Customer Follow-Up

After service resumes, the customer should receive a follow-up asking whether they still want to continue with their previous request.

If the customer wants to continue:

- The bot proceeds with the pending interaction.

If the customer does not want to continue:

- The bot politely closes the interaction.
- The customer is invited to contact the brand whenever assistance is required.

The intended follow-up behaviour is based on the customer's messages received during suspension.

---

# 16. Marketing and Promotional Communication

Brands should be able to use F.R.I.D.A.Y. to communicate with their existing customers.

Intended use cases include:

- Promotional messages.
- Product announcements.
- Special offers.
- Marketing campaigns.

This allows brands to use the messaging platform for both customer support and customer engagement.

Customer opt-out controls for promotional messages are excluded from the current scope and may be considered in future upgrades.

---

# 17. Multi-Platform Support

F.R.I.D.A.Y. should not be restricted to Telegram.

The intended platform support includes:

| Platform | Intended support |
|---|---|
| Telegram | Current implementation |
| WhatsApp | Planned |
| Instagram DMs | Planned |
| Other messaging platforms | Future expansion |

The product should eventually support different messaging platforms while maintaining the same overall conversational commerce experience.

The exact integration and deployment mechanism for each platform has not yet been finalized.

---

# 18. Performance and Availability Requirements

## 18.1 Response Speed

The current application takes approximately 10 seconds to respond.

The target is to optimize the response time to near-instant.

Response speed is an important part of the intended customer experience.

## 18.2 Availability

F.R.I.D.A.Y. should operate continuously, 24 hours a day, seven days a week.

This includes:

- Nights.
- Weekends.
- Holidays.

## 18.3 Platform Disconnection

If a messaging platform experiences an outage or disconnects from F.R.I.D.A.Y., the expected behaviour should be the same as service suspension.

The system should handle the interruption and subsequent recovery accordingly.

---

# 19. Conversation Reset and Memory

## 19.1 Current Conversation Reset

If the chatbot misunderstands a customer's request or produces an incorrect response, the current intended recovery method is:

1. Customer opts out of the current conversation thread.
2. Customer initiates a new thread.
3. A fresh interaction begins.

This behaviour is intended for the initial version.

It may be improved based on customer reviews and feedback.

## 19.2 Cross-Session Memory

Maintaining conversational context across separate sessions is not required in the current scope.

Cross-session conversational memory is reserved for future development.

Customer information and purchase history remain separate requirements and should still be maintained.

---

# 20. Language Support

## Current Scope

English-language interactions only.

## Future Scope

Support for additional languages may be introduced in future versions.

---

# 21. Current Implementation Status

The following is based on the attached `CLAUDE.md`, rather than assumptions about the intended final product.

## 21.1 Existing Implementation

The current F.R.I.D.A.Y. application contains:

- Telegram bot integration.
- Multi-agent conversational workflow.
- Supervisor-based intent classification.
- Product discovery.
- Product-query and intent classification.
- MongoDB integration.
- Short-term conversation memory.
- Product catalog retrieval.
- Order creation.
- Buy-agent workflow.
- Payment-agent workflow.
- Razorpay payment-link generation.
- Razorpay webhook integration.
- Payment-status verification.
- LangSmith tracing.
- LangSmith monitoring dashboard.

## 21.2 Existing Technical Components

| Component | Current implementation |
|---|---|
| Messaging interface | Telegram |
| Backend language | Python |
| Agent framework | LangGraph / LangChain |
| Database | MongoDB |
| Payment gateway | Razorpay |
| LLM access | OpenRouter and Gemini configuration |
| Observability | LangSmith |
| Webhook server | Flask |
| Monitoring backend | FastAPI |
| Dashboard | Static HTML |

## 21.3 Existing Limitations

According to the current `CLAUDE.md`:

- The support agent is currently a stub and is not implemented.
- Buy and payment workflows use LangGraph state machines.
- Their checkpointer uses `InMemorySaver`.
- Paused workflows can be lost if the bot process restarts.
- MongoDB stores flow flags, but those flags alone cannot restore a lost in-memory graph state.
- Testing currently consists of manual flow execution rather than a configured automated test suite.

## 21.4 Intended but Not Yet Fully Implemented Product Capabilities

The following are requirements of the envisioned product, not claims about existing functionality:

- Multi-brand onboarding.
- Brand-specific instances.
- Brand admin dashboard.
- Super Admin dashboard.
- WhatsApp integration.
- Instagram DM integration.
- Human representative takeover.
- Human-initiated conversations.
- Complete order tracking.
- Automatic shipping notifications.
- Brand product-management interface.
- Credit-based billing.
- Automatic credit exhaustion and suspension.
- Conversation recovery after suspension.
- Business analytics.
- Data exports.
- Marketing campaigns.
- Multi-brand operational management.

---

# 22. Current Scope and Future Scope

The following classification reflects the user's stated intentions.

## 22.1 Current Product Requirements

The intended product includes:

- Multi-brand platform.
- Super Admin, Brand Admin, and End User roles.
- Brand-specific instances.
- Brand-specific product databases.
- Basic conversational product discovery (keyword and maximum price; full natural-language search is in 22.2).
- Product-code search.
- Product images, prices, descriptions, and availability.
- Three-product initial catalog display and pagination.
- In-chat variant selection.
- Multiple unpaid orders.
- Individual order IDs.
- One-product/order-at-a-time payment.
- Unpaid-order cancellation.
- Address persistence.
- Razorpay payment verification.
- Order confirmation.
- Shipping notifications.
- Order tracking.
- Human escalation.
- Human representative takeover.
- Human-handled paid-order cancellation.
- Human-handled returns and exchanges.
- Brand conversation monitoring.
- Credit and token consumption monitoring.
- Business analytics.
- Data exports.
- Prepaid credit-based billing.
- Low-credit notifications.
- Automatic service suspension.
- Conversation recovery after suspension.
- Two-way brand/customer communication.
- Promotional messaging.
- English-language interactions.
- 24/7 operation.
- Near-instant responses.

## 22.2 Future Scope

The following have explicitly been deferred:

- Customizable brand system prompts.
- Cross-session conversational memory.
- Additional languages.
- Customer opt-out controls for promotional messages.
- Improvements to the conversation-reset experience.
- Payment link expiry.
- Full natural-language product search (colour filter, multi-word queries, safe handling of special characters). Basic keyword search stays as it is.
- Stock reservation at order creation. Today stock is reduced only after payment, so two customers can both pay for the last unit. The second payment is captured but no stock is left; the webhook only prints a warning.
- Handling a payment that arrives after stock ran out (for example a link issued earlier, or the last unit sold while the link was open). The webhook should flag the order, notify the customer and the brand, and refund through Razorpay, either automatically or after a brand decision. Today the pay flow only refuses to issue new links at zero stock.

## 22.3 Unanswered Decisions

These points must remain open until discussed or decided.

| Topic | Unanswered question |
|---|---|
| Cross-brand identity | Should the same customer be recognized across different brands? |
| Deployment | How should each brand's messaging-platform bot be connected and deployed? |
| Database organization | The precise separation of product, order, and admin-user data needs clarification. |
| Shipping integration | What exact integration mechanism will be used for brand-owned delivery systems? |
| Brand-specific configuration | What additional requirements can brands configure during onboarding? |
| Escalation scenarios | What complete set of issues should trigger human intervention? |

No assumptions should be made to resolve these decisions.

---

# 23. Product Success Criteria

The following are intended product outcomes, not established numerical KPIs.

F.R.I.D.A.Y. should achieve:

1. Customers can discover products without navigating a conventional e-commerce website.
2. Customers can complete the purchasing process entirely through messaging.
3. Customers can maintain multiple unpaid orders without confusing them with completed purchases.
4. Payment status is determined by verified payment events.
5. Customers receive automatic order and shipping notifications.
6. Customers can obtain tracking information through the conversation.
7. Brands can independently manage their product catalogs.
8. Brands can observe and manage customer conversations.
9. Human representatives can take over conversations when necessary.
10. Brands can monitor business performance and platform consumption.
11. Brands can operate through a prepaid credit system.
12. The platform can support multiple independent brands.
13. The customer experience is available continuously.
14. Response latency is reduced substantially from the current approximately 10 seconds.

---

# 24. Product Principles

The following principles summarize the product intentions expressed during the interview.

**1. Conversation-first commerce**

Customers should be able to perform their purchasing activities through messages.

**2. Minimal customer friction**

Customers should not repeatedly provide information that the system already has.

**3. Automation with human intervention**

The bot should handle routine interactions while allowing humans to resolve issues it cannot handle.

**4. Brand independence**

Each brand should have its own instance, product information, customer interactions, and management interface.

**5. Operational transparency**

Brands should be able to observe their conversations, business performance, and platform consumption.

**6. Usage-based payment**

Brands should pay through prepaid credits based on platform consumption.

**7. Continuous availability**

The service should remain available around the clock.

**8. Practical product development**

The initial product should focus on delivering its core functionality. Additional complexity should be introduced when justified by customer feedback, market research, and actual requirements.

---

# 25. Final Product Definition

F.R.I.D.A.Y. is a multi-tenant conversational commerce platform designed to help small Instagram businesses and D2C brands automate their customer interactions and purchasing workflows.

It provides an AI-powered messaging interface through which customers can discover products, explore catalogs, select variants, create orders, make payments, and track deliveries.

Each brand receives an independent instance with its own product catalog, customer conversations, management interface, and usage monitoring.

The platform also provides human handover capabilities, allowing brand representatives to intervene when automated assistance is insufficient.

F.R.I.D.A.Y. operates on a prepaid credit-based commercial model, with centralized platform management through a Super Admin interface.

Its long-term direction is to make conversational interfaces a complete alternative interaction layer for e-commerce, across messaging platforms such as Telegram, WhatsApp, and Instagram.

---

**Document status:** Initial PRD based on the founder interview. This document records the intended product behaviour and existing implementation separately. Unanswered decisions remain open for further discussion.

**Source basis:** Founder interview conducted on 18 December 2026 and the existing repository's `CLAUDE.md`.
