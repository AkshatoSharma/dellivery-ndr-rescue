# Discovery note

## The problem
About 18% of cash-on-delivery shipments fail on the first attempt. A desk of 40 people calls customers from a spreadsheet and reaches about 35% of them, usually after the courier has already marked the parcel for return. Each return costs the brand ₹150 to ₹200, and brands are leaving.

The delay is the real problem. Most customers still want the parcel. Nobody asks them in time.

## Who uses this

| Person | What they need |
|---|---|
| Customer | Fix the delivery in under a minute, in their own language, without an app or account |
| Desk agent (Fatima's team) | See who needs a person, take over, and act without opening the TMS |
| Ops head (Ritu) | How many parcels were rescued, how fast, and the cost of each |
| Courier (through the TMS) | One correct slot and address, never a duplicate |
| Brand | Fewer returns, and no promises made in its name |

## What we will measure

| Measure | Today | Goal |
|---|---|---|
| Customers contacted within 30 minutes | Not measured | All |
| Median time to resolve | Not measured | Under 2 hours |
| Re-attempt success | Not measured | Above 70% |
| RTO rate on pilot brands | 31% | Below 24% in 4 weeks |
| Cost per rescued parcel | Not measured | Under ₹10 |
| Wrong or double bookings | Not measured | Zero |

"Rescued" on our screen means **a new delivery is booked**. The sandbox does not report the delivery result, so re-attempt success and RTO rate must come from Dellivery's own data.

## In scope
- Chat in English, Hinglish, Hindi and Tamil for all five failure reasons.
- New slot, address correction with a pincode check, online payment, return to seller, STOP.
- One reminder, then the desk.
- Desk console with takeover, timeline, filters and metrics.
- Settings per brand: greeting, allowed actions and languages.

## Out of scope for the pilot, and why
- **Voice calls.** Chat covers the brief. Voice adds cost and a new way to mishear a date.
- **A real WhatsApp number.** Business approval takes longer than five days. The web chat uses the same agent, so WhatsApp becomes one more way in.
- **Webhook.** Karan says it drops events, so we would need polling anyway.
- **Courier app changes.** The TMS already shows our writes to the courier.

## Risks

| Risk | What we do |
|---|---|
| A misread message becomes a wrong booking | The customer sees the exact plan and must say yes before any write |
| A retry books twice | One idempotency key per decision, and we read the shipment before and after each write |
| The TMS is down | The decision is saved first and retried. The customer is told it is being saved |
| Personal data reaches an LLM provider | Messages that look like an address, a name or a secret are not sent. Numbers, emails and the first name are masked |
| The agent promises money | Replies are fixed templates. The LLM never writes to customers |
| Messages after STOP | Our own block is saved before the TMS call, so it holds even if the TMS is down |

## Questions for Dellivery
1. Is 31% RTO measured on all COD orders or only on failed first attempts? This changes the 24% goal.
2. Does "rescued" mean booked or delivered? Can we get the delivery result?
3. Does STOP cover one shipment or every shipment to that phone? Our choice for production is the phone. The demo uses one shipment, because all sandbox test orders share a phone.
4. May the desk still phone a customer who said STOP to messages?
5. Which hours may we send messages? We assume 09:00 to 21:00. A parcel that fails at 20:50 would then miss the 30 minute goal.
6. If the customer asks for a date more than 3 days away, should the desk get it? Today we offer the last allowed day.
7. Who approves the message text for each brand?

## Assumptions
A resolved chat is a confirmed outcome, including a return. Slots end at 12:00, 16:00 and 20:00, and we do not book a slot that has already ended today.
