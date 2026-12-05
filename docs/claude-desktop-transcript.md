
What's the error rate for the payments service over the last 5 minutes?

The payments error rate over the last 5 minutes is 9.24% (HTTP 5xx responses as a share of all requests), checked around 03:35 IST.

Window	Error rate
1 minute	1.63%
5 minutes	9.24%
1 hour	8.76%
Recent trend: the last minute is much lower than the 5-minute figure. That may be a recovery, but one short window doesn't confirm it, especially with the 1-hour rate still at 8.76%.
Error types: the logs show 500 unhandled exception, 502 bad reply from upstream and 503 dependency unavailable, across several paths including /pay.
Clustering: of the 50 newest error lines, 40 fall between about 03:31:29 and 03:32:03 IST, and the other 10 are spread over 03:32:25–03:34:55. The query hit my 50-line limit, so older errors in the window aren't shown.
Pods: I saw no payments pod in the demo namespace, so I couldn't check its health. crasher (Error, 329 restarts) and badimage (ImagePullBackOff) are unhealthy there, but nothing I saw links them to payments.

Next step: find which namespace payments runs in, and check its upstream or dependency for the 502s and 503s. The 500s need a stack trace, which these log lines don't include. I can also re-check the 1-minute and 5-minute rates to see whether the drop holds.

Show me the three most recent error logs for payments.

Here are the three most recent payments error logs, newest first. Times are converted to IST, 6 Dec.

Time (IST)	Code	Path	Message
03:36:07.709	500	/items	unhandled exception
03:36:06.708	502	/	bad reply from upstream
03:36:06.707	503	/items	dependency unavailable

All three are newer than the errors I pulled earlier, so payments was still failing after the lower 1-minute reading. Three lines can't show whether the rate has climbed again, but I can re-check it if you like.

Are any pods unhealthy in the demo namespace?

Yes, 2 of the 3 pods in demo are unhealthy.

Pod	Status	Ready	Restarts	Health
badimage-75fbf79c97-4pdx5	ImagePullBackOff (Pending)	0/1	0	Unhealthy
crasher-547d45b6cb-x497f	Error	0/1	329	Unhealthy
healthy-55879489f5-wn4kq	Running	1/1	23	Running and ready
badimage: Kubernetes can't pull its container image. Common causes are a wrong image name or tag, missing registry credentials, or a network problem reaching the registry.
crasher: its container keeps failing and restarting. I found no logs for service crasher over the last 15 minutes or 7 days, so the cause is still unknown. It may write nothing, or its logs may not be collected under that name.
healthy: it's fine now, but 23 restarts are worth a look. The total doesn't show when they happened.

To find the causes, run these (my observability tools don't provide pod events or previous-container logs):

bash
kubectl -n demo describe pod badimage-75fbf79c97-4pdx5
kubectl -n demo logs crasher-547d45b6cb-x497f --previous
kubectl -n demo describe pod crasher-547d45b6cb-x497f
kubectl -n demo describe pod healthy-55879489f5-wn4kq

In the describe output, check Events for the image pull error, and Last State, exit code and finish time for the restarts. If you paste the results here, I can diagnose them.

What about the default namespace?

I couldn't check the default namespace because access was denied (HTTP 403). That means its pod health is unknown, not that it's healthy or empty.

The observability tool runs as the service account system:serviceaccount:demo:obs-mcp-reader, which isn't allowed to list pods in default.

To check it yourself, with your own kubectl access:

bash
kubectl get pods -n default

Paste the output here and I can go through it.

If the tool should have this access, a cluster admin can grant it read-only rights in that namespace only:

bash
kubectl -n default create role obs-mcp-pod-reader --verb=get,list --resource=pods
kubectl -n default create rolebinding obs-mcp-pod-reader \
  --role=obs-mcp-pod-reader \
  --serviceaccount=demo:obs-mcp-reader

This changes cluster permissions, so check first that limiting it to demo wasn't intentional. I haven't run either change.