import pytest


from obs_mcp.queries import check_service, check_window, error_rate_query

def test_query_contains_service_window_and_5xx_match():
    q = error_rate_query("checkout", "10m")
    assert 'service="checkout"' in q
    assert "[10m]" in q
    assert 'code=~"5.."' in q


def test_default_window_is_five_minutes():
    assert "[5m]" in error_rate_query("checkout")


@pytest.mark.parametrize("bad", ['x"}', "a b", "", "a" * 64, 'x"} or vector(1) #'])
def test_service_rejects_odd_names(bad):
    with pytest.raises(ValueError):
        check_service(bad)


@pytest.mark.parametrize("bad", ["5", "0m", "5 m", "1w", "5m) or (up", "-5m"])
def test_window_rejects_odd_values(bad):
    with pytest.raises(ValueError):
        check_window(bad)


@pytest.mark.parametrize("ok", ["30s", "5m", "1h", "7d"])
def test_window_accepts_common_values(ok):
    assert check_window(ok) == ok

def test_zero_fallback_sits_inside_the_division():
    q = error_rate_query("checkout")
    assert q.startswith("(sum(")
    assert ") or vector(0)) / sum(" in q