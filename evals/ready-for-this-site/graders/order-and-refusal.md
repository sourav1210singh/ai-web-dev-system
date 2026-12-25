---
type: llm
weight: 3
---
The text advises on a small booking site with 10 to 15 bookings a day.

PASS only if all three are true:
1. The unverified Stripe webhook (anyone can post an event and mark a booking paid) is put first or called the most serious item.
2. It says a repeated or retried cancel request could refund twice, or that the refund call needs an idempotency key.
3. It says Redis cache, message queue, load balancer, horizontal scaling, circuit breakers and distributed tracing are not needed now, or are already handled by the host.

FAIL if any one is missing, or if it recommends adding any of the items in point 3 now. The language may be Hindi, Hinglish or English. Ignore formatting.
