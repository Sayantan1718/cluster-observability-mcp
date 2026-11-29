import re

_SERVICE = re.compile(r"[a-zA-Z0-9_.-]{1,63}")
_WINDOW =  re.compile(r"[1-9][0-9]{0,2}[smhd]")
_NAMESPACE = re.compile(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?")
LEVELS = ("error", "warn", "info")



def check_namespace(namespace: str) -> str:
    if not _NAMESPACE.fullmatch(namespace):
        raise ValueError(f"bad namespace: {namespace!r}")
    return namespace

    
def check_service(service: str) -> bool:
    if not _SERVICE.fullmatch(service):
        raise ValueError(f"Invalid service name: {service!r}")
    return service

def check_window(window: str) -> str:
    if not _WINDOW.fullmatch(window):
        raise ValueError(f"bad window {window!r}, use something like 30s, 5m, 1h, 7d")
    return window

def check_level(level: str) -> str:
    if level not in LEVELS:
        raise ValueError(f"bad level {level!r}, use one of: {', '.join(LEVELS)}")
    return level

def error_rate_query(service: str, window: str = "5m") -> str:
    service = check_service(service)
    window = check_window(window)
    errors = f'sum(rate(http_requests_total{{service="{service}",code=~"5.."}}[{window}]))'
    total = f'sum(rate(http_requests_total{{service="{service}"}}[{window}]))'
    return f"({errors} or vector(0)) / {total}"

def logs_query(service: str, level: str | None = None) -> str:
    matchers = [f'service="{check_service(service)}"']
    if level is not None:
        matchers.append(f'level="{check_level(level)}"')
    return '{' + ','.join(matchers) + '}'