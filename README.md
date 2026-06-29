# Challenge: The Connection Pool Starvation

Welcome to your GetIn Club Sandbox!

## PagerDuty — `API_TIMEOUT_SPIKE` on `/api/checkout`

**SRE Team:** 503 errors everywhere. **DB CPU: 10%** (healthy). **Connection pool: 50/50** (maxed). Requests timing out waiting for a connection.

**Root cause:** DB connection acquired for the **entire** checkout — held open during the **2-second Stripe API call**.

---

## The trap

```python
await pool.acquire()
try:
    user = fetch_user()                    # 5ms
    charge = await stripe.charge_card()    # 2000ms — connection held hostage!
    save_receipt(charge)
finally:
    pool.release()
```

50 concurrent users = pool exhausted. User #51 gets a timeout. Database is fine — **your app** is starving the pool.

---

## Your task

Edit **`process_checkout()`** in `checkout_service.py` — **tighten transaction scope**:

1. **Acquire → fetch user → release** (fast DB read only).
2. **Call `stripe.charge_card()` with NO connection held.**
3. **Acquire → save receipt → release** (fast DB write only).

**Hint:**

```python
await pool.acquire()
try:
    user = {"id": user_id, "email": "user@test.com"}
finally:
    pool.release()

charge_result = await stripe.charge_card(amount)

await pool.acquire()
try:
    receipt = {"user_id": user_id, "txn_id": charge_result["txn_id"]}
finally:
    pool.release()

return {"status": "SUCCESS", "receipt": receipt}
```

Do **not** modify `ConnectionPool`, `MockStripeAPI`, `pool`, or `stripe`.

---

## Expected pool monitor (after fix)

```text
[T+0.01s] All 60 requests call Stripe concurrently. (No DB connections held!)
✅ POOL STABILIZED: 60/60 success | Peak Pool Usage: 2/50 (4%)
```

---

## Local setup

```bash
pip install -r requirements.txt
pytest -v
```

Note: tests fire 60 concurrent checkouts with a 2s Stripe mock — expect ~2–3s runtime.

---

## Workflow

1. Fix `process_checkout()` in `checkout_service.py`.
2. Run `pytest -v`.
3. Commit, push, open a PR against `main`.

## Push as GitHub template

Repo name: **`template-python-connection-pool-starvation`**

Enable **Settings → Template repository** after pushing to your org.

---

## Book vs Prod

| Book | Prod |
|------|------|
| Wrap business logic in one transaction | Scope transactions to DB ops only — never hold connections during HTTP calls |

## Want the full sprint?

Step up to **Distributed Systems & Circuit Breakers** — timeouts, retries, and circuit breakers for external APIs.
