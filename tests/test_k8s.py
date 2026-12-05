import httpx
import pytest

from obs_mcp.k8s import KubernetesError, list_pods
from obs_mcp.queries import check_namespace

pytestmark = pytest.mark.anyio


def make_pod(name, phase="Running", statuses=None, deleting=False):
    meta = {"name": name, "creationTimestamp": "2026-11-30T10:00:00Z"}
    if deleting:
        meta["deletionTimestamp"] = "2026-11-30T10:05:00Z"
    return {
        "metadata": meta,
        "status": {"phase": phase, "containerStatuses": statuses or []},
    }


def serve(items, code=200):
    def handler(request):
        return httpx.Response(code, json={"items": items})

    return httpx.AsyncClient(
        base_url="https://k8s.test", transport=httpx.MockTransport(handler)
    )


async def one(pod):
    async with serve([pod]) as http:
        return (await list_pods(http, "demo"))[0]


async def test_healthy_pod():
    pod = make_pod("a", statuses=[{"ready": True, "restartCount": 0, "state": {"running": {}}}])
    info = await one(pod)
    assert (info.status, info.ready, info.restarts) == ("Running", "1/1", 0)


async def test_crash_loop_shows_reason_not_phase():
    pod = make_pod(
        "b",
        statuses=[
            {
                "ready": False,
                "restartCount": 7,
                "state": {"waiting": {"reason": "CrashLoopBackOff"}},
            }
        ],
    )
    info = await one(pod)
    assert info.status == "CrashLoopBackOff"
    assert info.phase == "Running"
    assert (info.ready, info.restarts) == ("0/1", 7)


async def test_image_pull_failure():
    pod = make_pod(
        "c",
        phase="Pending",
        statuses=[{"ready": False, "state": {"waiting": {"reason": "ImagePullBackOff"}}}],
    )
    assert (await one(pod)).status == "ImagePullBackOff"


async def test_finished_container_reports_its_reason():
    pod = make_pod(
        "d",
        phase="Succeeded",
        statuses=[{"ready": False, "state": {"terminated": {"reason": "Completed"}}}],
    )
    assert (await one(pod)).status == "Completed"


async def test_pod_not_scheduled_yet_falls_back_to_phase():
    info = await one(make_pod("e", phase="Pending"))
    assert (info.status, info.ready) == ("Pending", "0/0")


async def test_terminating_pod():
    pod = make_pod("f", deleting=True)
    assert (await one(pod)).status == "Terminating"


async def test_request_path_and_limit():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["limit"] = request.url.params["limit"]
        return httpx.Response(200, json={"items": []})

    async with httpx.AsyncClient(
        base_url="https://k8s.test", transport=httpx.MockTransport(handler)
    ) as http:
        await list_pods(http, "demo", limit=50)
    assert seen == {"path": "/api/v1/namespaces/demo/pods", "limit": "50"}


async def test_forbidden_raises():
    async with serve([], code=403) as http:
        with pytest.raises(KubernetesError, match="403"):
            await list_pods(http, "demo")

async def test_forbidden_shows_the_api_message():
    def handler(request):
        return httpx.Response(403, json={"message": 'pods is forbidden: cannot list resource "pods"'})

    async with httpx.AsyncClient(
        base_url="https://k8s.test", transport=httpx.MockTransport(handler)
    ) as http:
        with pytest.raises(KubernetesError, match="cannot list resource"):
            await list_pods(http, "demo")

            
@pytest.mark.parametrize("name", ["demo", "kube-system", "a1"])
def test_good_namespaces(name):
    assert check_namespace(name) == name


@pytest.mark.parametrize("name", ["", "Demo", "a_b", "../x", "-demo"])
def test_bad_namespaces(name):
    with pytest.raises(ValueError):
        check_namespace(name)

async def test_forbidden_shows_the_api_message():
    def handler(request):
        return httpx.Response(403, json={"message": 'pods is forbidden: cannot list resource "pods"'})

    async with httpx.AsyncClient(
        base_url="https://k8s.test", transport=httpx.MockTransport(handler)
    ) as http:
        with pytest.raises(KubernetesError, match="cannot list resource"):
            await list_pods(http, "demo")