# Project endpoint clearance

Use the same scitex_sdk.grades calls in the Hub assistant and apps.
Pass the request, explicit project ID, and registered ID of the endpoint that
will receive the material. Call endpoint_may_receive(request, project_id,
endpoint_id, grade) when the grade is known, or endpoint_may_receive_path(request,
project_id, endpoint_id, relative) for a project file or folder. Send only on an
affirmative result. The grade must fit both ceilings. Missing policy,
unknown endpoints and unknown grades deny the send.

The project settings screen reads endpoint_clearances(request, project_id) and saves
through set_endpoint_clearance(request, project_id, endpoint_id, ceiling). A ceiling
of None revokes the decision. The SDK verifies project write access and
stores the latest decision, including revocations, with the verified
actor ID and UTC timestamp. Apply the normal host CSRF protection to the
settings write route.

| Django setting | Contract |
|---|---|
| SCITEX_ENDPOINT_CLEARANCE_DIR | Existing server-owned directory outside all project workspaces and inaccessible to workspace processes. One file per canonical project ID. Use a shared store and reliable filesystem locking across all writing processes. |
| SCITEX_ENDPOINT_CLEARANCE_LIMIT | Callable taking a stable endpoint ID. Returns the deployment ceiling or None for an unknown endpoint. The ID must identify the actual destination. |
| SCITEX_ENDPOINT_CLEARANCE_ACTOR | Callable taking the request. Returns the stable ID of a verified person or None. Deny service and delegated machine credentials here. |

The callables may be configured by dotted path. A deployment needs
explicit project decisions before enabling sends.
