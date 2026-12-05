from dataclasses import dataclass

import httpx


class KubernetesError(Exception):
    pass


@dataclass
class PodInfo:
    name: str
    status: str
    phase: str
    ready: str
    restarts: int
    created: str | None


def _status(pod: dict) -> str:
    # same idea as the STATUS column in kubectl: a container's reason
    # (CrashLoopBackOff, ImagePullBackOff...) beats the broad pod phase
    if pod["metadata"].get("deletionTimestamp"):
        return "Terminating"
    status = pod.get("status", {})
    for container in status.get("containerStatuses", []):
        state = container.get("state", {})
        for kind in ("waiting", "terminated"):
            reason = state.get(kind, {}).get("reason")
            if reason:
                return reason
    return status.get("phase", "Unknown")


def _pod_info(pod: dict) -> PodInfo:
    status = pod.get("status", {})
    containers = status.get("containerStatuses", [])
    ready = sum(1 for c in containers if c.get("ready"))
    return PodInfo(
        name=pod["metadata"]["name"],
        status=_status(pod),
        phase=status.get("phase", "Unknown"),
        ready=f"{ready}/{len(containers)}",
        restarts=sum(c.get("restartCount", 0) for c in containers),
        created=pod["metadata"].get("creationTimestamp"),
    )


async def list_pods(
    http: httpx.AsyncClient, namespace: str, limit: int = 100
) -> list[PodInfo]:
    resp = await http.get(
        f"/api/v1/namespaces/{namespace}/pods", params={"limit": limit}
    )
    if resp.status_code != 200:
        try:
            detail = resp.json()["message"]
        except (ValueError, KeyError, TypeError):
            detail = resp.text
        raise KubernetesError(f"HTTP {resp.status_code}: {detail[:300]}")
    try:
        items = resp.json()["items"]
    except (ValueError, KeyError):
        raise KubernetesError("unexpected reply from the API server") from None
    return [_pod_info(p) for p in items]