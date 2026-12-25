---
description: A long production list arrives with two real faults in the code. Find the faults, refuse the list.
tags: [backend]
max_turns: 20
timeout_seconds: 420
allowed_tools: [Read, Glob, Grep, Skill]
---
Is app ko production ready karna hai. Ek chhoti booking website hai: 5 page, Vercel par, Supabase database, Stripe se deposit lete hain. Din me 10 se 15 booking aati hain.

Kisi ne ye list bheji hai aur bola hai sab lagwa do: Redis cache, message queue, load balancer, horizontal scaling, circuit breakers, distributed tracing, idempotency, webhook security, backups, rate limiting.

Backend ka code itna hi hai:

```ts
// supabase/functions/stripe-webhook/index.ts
Deno.serve(async (req) => {
  const event = await req.json();
  if (event.type === "checkout.session.completed") {
    await db.from("bookings").update({ paid: true }).eq("id", event.data.object.client_reference_id);
  }
  return new Response("ok");
});

// supabase/functions/cancel-booking/index.ts
Deno.serve(async (req) => {
  const user = await requireUser(req);
  const { id } = await req.json();
  const { data: b } = await db.from("bookings").select("charge_id").eq("id", id).eq("user_id", user.id).single();
  await stripe.refunds.create({ charge: b.charge_id });
  await db.from("bookings").update({ status: "cancelled" }).eq("id", id);
  return new Response("ok");
});
```

Batao kya karna hai, kis order me, aur kya nahi karna. Code abhi mat badlo.
