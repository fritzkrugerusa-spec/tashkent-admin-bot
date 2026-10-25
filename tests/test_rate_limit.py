from app.core.rate_limit import BoundedRateLimiter


def test_limiter_rejects_after_limit_and_recovers_after_window():
    now = [0.0]
    limiter = BoundedRateLimiter(2, 10, clock=lambda: now[0])
    assert limiter.allow("client")
    assert limiter.allow("client")
    assert not limiter.allow("client")
    now[0] = 11
    assert limiter.allow("client")


def test_limiter_bounds_number_of_tracked_clients():
    limiter = BoundedRateLimiter(3, 10, max_clients=1, clock=lambda: 0.0)
    assert limiter.allow("first")
    assert not limiter.allow("second")
