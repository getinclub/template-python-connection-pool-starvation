"""
The Connection Pool Starvation — tighten transaction scope in process_checkout().

Edit process_checkout() only. Do not modify mock infrastructure below.
"""

import asyncio

# ── Mock infrastructure (DO NOT MODIFY) ──────────────────────────────────────


class ConnectionPool:
    def __init__(self, max_size: int) -> None:
        self.max_size = max_size
        self.active_connections = 0
        self.timeouts = 0
        self.peak_connections = 0

    async def acquire(self) -> None:
        if self.active_connections >= self.max_size:
            self.timeouts += 1
            raise TimeoutError(
                "Connection pool exhausted! Request timed out waiting for a connection.",
            )
        self.active_connections += 1
        self.peak_connections = max(self.peak_connections, self.active_connections)

    def release(self) -> None:
        self.active_connections -= 1

    def reset(self) -> None:
        self.active_connections = 0
        self.timeouts = 0
        self.peak_connections = 0


class MockStripeAPI:
    async def charge_card(self, amount: float) -> dict:
        """Simulates a slow 3rd-party network call (~2 seconds)."""
        await asyncio.sleep(2.0)
        return {"status": "success", "txn_id": "tx_98765"}


pool = ConnectionPool(max_size=50)
stripe = MockStripeAPI()

# ── YOUR FIX ─────────────────────────────────────────────────────────────────


async def process_checkout(user_id: str, amount: float) -> dict:
    """
    Processes a checkout.
    Must fetch user, charge card, and save receipt.
    """
    # 🚨 BUG: acquiring the DB connection for the ENTIRE function!
    await pool.acquire()
    try:
        user = {"id": user_id, "email": "user@test.com"}

        # Stripe call holds the connection hostage for ~2 seconds
        charge_result = await stripe.charge_card(amount)

        receipt = {"user_id": user_id, "txn_id": charge_result["txn_id"]}

        return {"status": "SUCCESS", "receipt": receipt}
    finally:
        pool.release()
