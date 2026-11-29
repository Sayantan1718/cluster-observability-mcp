import json
import logging
import random
import sys
import time

from prometheus_client import Counter, start_http_server

REQUESTS = Counter("http_requests", "HTTP requests served", ["service", "code"])

# service -> (requests per second, normal share of 5xx replies)
SERVICES = {
    "checkout": (4, 0.03),
    "catalog": (8, 0.005),
    "payments": (3, 0.02),
}
PATHS = ["/", "/items", "/cart", "/pay", "/health"]
SERVER_ERRORS = {
    "500": "unhandled exception",
    "502": "bad reply from upstream",
    "503": "dependency unavailable",
}

log = logging.getLogger("workload")


def error_chance(service: str, base: float, started: float) -> float:
    # payments has a bad minute in every five
    if service == "payments" and (time.time() - started) % 300 >= 240:
        return 0.35
    return base


def pick_code(chance: float) -> str:
    roll = random.random()
    if roll < chance:
        return random.choice(list(SERVER_ERRORS))
    if roll < chance + 0.05:
        return random.choice(["400", "404"])
    return "200"


def emit(service: str, code: str) -> None:
    if code.startswith("5"):
        level, msg = "error", SERVER_ERRORS[code]
    elif code.startswith("4"):
        level, msg = "warn", "client error"
    else:
        level, msg = "info", "request ok"
    line = json.dumps(
        {
            "level": level,
            "service": service,
            "code": code,
            "path": random.choice(PATHS),
            "msg": msg,
        }
    )
    log.info(line)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    start_http_server(8000)
    started = time.time()
    while True:
        for service, (rps, base) in SERVICES.items():
            chance = error_chance(service, base, started)
            for _ in range(random.randint(rps - 1, rps + 1)):
                code = pick_code(chance)
                REQUESTS.labels(service=service, code=code).inc()
                emit(service, code)
        time.sleep(1)


if __name__ == "__main__":
    main()