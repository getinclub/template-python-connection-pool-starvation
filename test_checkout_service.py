"""CI grader — validates connection pool scoping in process_checkout()."""

import asyncio
import inspect

import pytest

from checkout_service import pool, process_checkout
from pool_monitor import simulate_concurrent_checkouts

PEAK_POOL_THRESHOLD = 10


@pytest.fixture(autouse=True)
def reset_pool():
    pool.reset()
    yield
    pool.reset()


@pytest.mark.asyncio
async def test_single_checkout_succeeds():
    result = await process_checkout("user_1", 50.0)
    assert result["status"] == "SUCCESS"
    assert "receipt" in result
    assert pool.timeouts == 0


@pytest.mark.asyncio
async def test_sixty_concurrent_checkouts_no_timeouts():
    tasks = [process_checkout(f"user_{i}", 100.0) for i in range(60)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    timeout_errors = [r for r in results if isinstance(r, TimeoutError)]
    assert len(timeout_errors) == 0, (
        f"{len(timeout_errors)} requests timed out! "
        "Your connection pool is exhausted. Release the DB connection "
        "BEFORE calling stripe.charge_card(), and acquire again only to save the receipt."
    )


@pytest.mark.asyncio
async def test_all_sixty_checkouts_succeed():
    tasks = [process_checkout(f"user_{i}", 100.0) for i in range(60)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    successes = [r for r in results if isinstance(r, dict) and r.get("status") == "SUCCESS"]
    assert len(successes) == 60, (
        f"Expected 60 successful checkouts, got {len(successes)}. "
        "Ensure Stripe is still called and the receipt is saved."
    )


@pytest.mark.asyncio
async def test_peak_pool_usage_stays_low():
    tasks = [process_checkout(f"user_{i}", 100.0) for i in range(60)]
    await asyncio.gather(*tasks, return_exceptions=True)

    assert pool.timeouts == 0, (
        "Pool experienced timeouts — connections were held too long during external API calls."
    )
    assert pool.peak_connections <= PEAK_POOL_THRESHOLD, (
        f"Peak pool usage was {pool.peak_connections}/{pool.max_size}. "
        f"Expected <= {PEAK_POOL_THRESHOLD} when connections are released before Stripe calls."
    )


@pytest.mark.asyncio
async def test_stripe_called_outside_acquire_block():
    source = inspect.getsource(process_checkout)
    # Heuristic: charge_card should not appear between acquire and its matching release
    # Simple check — at least two acquire calls (fetch + save) or release before charge
    acquire_count = source.count("pool.acquire")
    release_count = source.count("pool.release")
    assert acquire_count >= 2, (
        "Use separate acquire/release blocks for fetch-user and save-receipt DB operations."
    )
    assert release_count >= 2, (
        "Release the connection before stripe.charge_card() and re-acquire to save the receipt."
    )
    assert "charge_card" in source


@pytest.mark.asyncio
async def test_pool_monitor_passes():
    result = await simulate_concurrent_checkouts(process_checkout)
    assert not result.starvation, f"Pool starvation detected.\n\n{result.report}"
    assert result.successes == 60
    assert "✅ POOL STABILIZED" in result.report
