import pytest

from obs_mcp.queries import check_level, logs_query


def test_service_only():
    assert logs_query("checkout") == '{service="checkout"}'


def test_service_and_level():
    assert logs_query("checkout", "error") == '{service="checkout",level="error"}'


@pytest.mark.parametrize("bad", ["ERROR", "debug", "", "error ", 'error"} or {job=~".+"'])
def test_level_rejects_unknown_values(bad):
    with pytest.raises(ValueError):
        check_level(bad)


def test_injected_service_name_is_rejected():
    with pytest.raises(ValueError):
        logs_query('x"} or {job=~".+"}')