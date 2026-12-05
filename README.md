# cluster-observability-mcp

An MCP server that lets an LLM ask questions about a running system: error rates from Prometheus, recent log lines from Loki, and pod state from Kubernetes. It answers things like "what's the error rate on payments in the last 5 minutes?" or "are any pods unhealthy in demo?" from live data, and it can only read.

## Why this exists

On-call questions usually mean three tools and three query languages. This server puts the common read-only lookups behind four typed tools, so any MCP client can answer them in plain language. The interesting part is not the queries. It is keeping the access safe: inputs are validated before they reach a query, backends are only reachable through a read-only proxy, and the Kubernetes credential can list pods in one namespace and do nothing else.

## What it does

| Tool | Arguments | Returns |
|---|---|---|
| `ping` | none | `pong`, to check the server is alive |
| `get_error_rate` | `service`, `window` (default `5m`) | ratio of 5xx responses to all responses, `null` if there was no traffic |
| `get_recent_logs` | `service`, `level` (`error`, `warn`, `info`, optional), `window` (default `15m`), `limit` (default 20, max 100) | newest log lines first, each cut to 500 characters |
| `get_pod_status` | `namespace` (default `demo`) | pods with status, ready count, restarts and creation time, at most 100 |

Example, `get_error_rate` for `payments`:

```json
{
  "service": "payments",
  "window": "5m",
  "error_rate": 0.0627,
  "query": "(sum(rate(http_requests_total{service=\"payments\",code=~\"5..\"}[5m])) or vector(0)) / sum(rate(http_requests_total{service=\"payments\"}[5m]))"
}
```

`status` in `get_pod_status` is the container's own reason when there is one (`CrashLoopBackOff`, `ImagePullBackOff`, `Completed`), and falls back to the pod phase.

## Transcripts

- [docs/transcript.txt](docs/transcript.txt): a scripted client calling every tool over HTTP, including a refused request.
- [docs/claude-desktop-transcript.md](docs/claude-desktop-transcript.md): the same questions asked in plain language in Claude Desktop, unedited.

Numbers differ between runs. The demo workload spikes payments errors for the last minute of every five-minute cycle.

## How it works

```
MCP client ──► MCP server ──► read-only proxy ──► Prometheus
                    │                         └─► Loki
                    └──► Kubernetes API (ServiceAccount: get/list pods, one namespace)
```

- The server is built on the MCP Python SDK. Tools return typed results, so clients get structured output.
- `service` and `window` go through allowlist checks before they are placed in a PromQL or LogQL query. A bad value becomes a tool error, never a query.
- `service` and `level` are the shared labels between metrics and logs, which is what lets one question span both.
- Kubernetes is called directly over HTTPS with a bearer token and the cluster CA. No kubeconfig and no extra client library.
- Log lines are untrusted text. They are truncated, capped, and the tool description tells the model to treat them as data. This reduces prompt injection risk but does not remove it.

## Read-only by design

The credentials are read-only on purpose, and each backend enforces it its own way.

- **Prometheus and Loki** have no logins. An nginx proxy ([configs/readonly-proxy.conf](configs/readonly-proxy.conf)) sits in front and forwards only `GET` on the exact query paths the tools use: `/api/v1/query` and `/api/v1/query_range` for Prometheus, `/loki/api/v1/query_range` for Loki. Everything else returns 403, including Loki's push, flush and delete endpoints and Prometheus's admin and lifecycle paths. The server is configured to use the proxy ports, not the backends.
- **Kubernetes** uses a ServiceAccount with a Role that allows `get` and `list` on `pods` in the `demo` namespace only ([configs/k8s/rbac.yml](configs/k8s/rbac.yml)). Asking for any other namespace gets a 403 from the cluster itself.

## Setup

Tested on Windows 11 with PowerShell. Requirements: Docker Desktop with Kubernetes enabled (kubeadm), `kubectl`, [uv](https://docs.astral.sh/uv/) and Python 3.14.

1. Create the demo pods and the read-only account:

   ```powershell
   kubectl config use-context docker-desktop
   kubectl apply -f configs/k8s/demo.yml
   kubectl apply -f configs/k8s/rbac.yml
   ```

2. Save the cluster CA and a short-lived token. Both are git-ignored.

   ```powershell
   New-Item -ItemType Directory -Force .secrets | Out-Null
   $b64 = kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}'
   [Text.Encoding]::ASCII.GetString([Convert]::FromBase64String($b64)) | Out-File -Encoding ascii .secrets\ca.crt
   "K8S_TOKEN=$(kubectl create token obs-mcp-reader -n demo --duration=24h)" | Out-File -Encoding ascii .env
   ```

3. Start everything:

   ```powershell
   docker compose up -d --build
   ```

   This runs Prometheus, Loki, Alloy (ships container logs to Loki), a sample workload, the read-only proxy and the MCP server.

4. Run the demo client:

   ```powershell
   uv run python examples/demo_client.py docs/transcript.txt
   ```

The token expires after 24 hours. Repeat the token line in step 2, then run `docker compose up -d mcp-server`.

## Using it from a client

The server listens on `http://localhost:3001/mcp` (streamable HTTP, bound to your machine only), or runs over stdio when `MCP_TRANSPORT` is not set.

Claude Desktop, over stdio, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "cluster-observability": {
      "command": "uv",
      "args": ["run", "--directory", "D:\\path\\to\\this\\repo", "python", "-m", "obs_mcp.server"],
      "env": {
        "K8S_API_URL": "https://kubernetes.docker.internal:6443",
        "K8S_CA_FILE": "D:\\path\\to\\this\\repo\\.secrets\\ca.crt",
        "K8S_TOKEN": "<token from step 2>"
      }
    }
  }
}
```

Settings, all optional:

| Variable | Default | Purpose |
|---|---|---|
| `PROMETHEUS_URL` | `http://localhost:9091` | Prometheus read-only proxy |
| `LOKI_URL` | `http://localhost:3101` | Loki read-only proxy |
| `K8S_API_URL` | `https://127.0.0.1:6443` | Kubernetes API server |
| `K8S_CA_FILE` | system certificates | CA that signed the API server certificate |
| `K8S_TOKEN` | empty | ServiceAccount token |
| `MCP_TRANSPORT` | stdio | set to `http` for streamable HTTP |
| `MCP_HOST` | `127.0.0.1` | bind address for HTTP (the container sets `0.0.0.0`) |

## Tests

```powershell
uv sync
uv run python -m pytest -q
```

69 tests cover query building and input checks, the Prometheus, Loki and Kubernetes clients (against fake HTTP transports), and the tool schemas and error paths. Nothing in the tests touches the network. Use `python -m pytest` rather than the `pytest` launcher if Windows blocks unsigned executables.

## Versions tested against

- MCP spec 2026-07-28. The SDK client negotiated this version with the server.
- MCP Python SDK 2.3.0, Python 3.14
- Prometheus 3.15.1, Loki 3.7.11, Alloy 1.22.0, nginx 1.29.8
- Dependencies are pinned in `pyproject.toml` and `uv.lock`

## Limitations

- Prometheus (9090) and Loki (3100) are still published on your machine for local development, which bypasses the proxy. Remove those `ports:` lines for anything beyond a laptop.
- Alloy reads container logs through the Docker socket. That is fine for a local demo and not something to copy to a shared host.
- The MCP HTTP endpoint has no authentication. It is bound to localhost and should stay that way.
- Loki keeps data inside its container, so logs disappear when the container is recreated.
- The Kubernetes role covers one namespace. Widening it means editing the Role, on purpose.
- Log text comes from the monitored service. Treat what the model reports from it as data to check.
- Log timestamps are UTC. The demo workload is synthetic.

## Project layout

```
src/obs_mcp/    server, query builders, Prometheus / Loki / Kubernetes clients
tests/          unit tests
configs/        Prometheus, Alloy, proxy and Kubernetes manifests
workload/       sample service that emits request metrics and JSON logs
examples/       demo client
docs/           recorded transcripts
```

## License

MIT, see [LICENSE](LICENSE).