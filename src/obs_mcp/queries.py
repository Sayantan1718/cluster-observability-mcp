import re

_SERVICE = re.compile(r"[a-zA-Z0-9_.-]{1,63}")
_WINDOW =  re.compile(r"[1-9][0-9]{0,2}[smhd]")

def check_service(service: str) -> bool:
    if not _SERVICE.fullmatch(service):
        raise ValueError(f"Invalid service name: {service}")
    return service

def check_window(window: str) -> str:
    if not _WINDOW.fullmatch(window):
        raise ValueError(f"bad window {window!r}, use something like 30s, 5m, 1h, 7d")
    return window

def error_rate_query(service: str, window: str = "5m") -> str:
    service = check_service(service)
    window = check_window(window)
    errors = f'sum(rate(http_requests_total{{service="{service}",code=~"5.."}}[{window}]))'
    total = f'sum(rate(http_requests_total{{service="{service}"}}[{window}]))'
    return f"({errors} or vector(0)) / {total}"

def test_zero_fallback_sits_inside_the_division():
    q = error_rate_query("checkout")
    assert q.startswith("(sum(")
    assert ") or vector(0)) / sum(" in q