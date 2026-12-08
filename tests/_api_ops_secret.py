"""A leaf whose create answers a one-time secret, and the host that serves it."""

from types import SimpleNamespace

from scitex_sdk.app.api_exec import ApiCaller
from scitex_sdk.app.api_ops import ApiOperation, build_plugin
from scitex_sdk.app.api_plugin import ApiField, ApiPluginRef
from scitex_sdk.app.api_serve import InMemoryIdempotencyStore, api_urlpatterns

OPERATIONS = (
    ApiOperation(
        "vault",
        "keys",
        "create",
        "tests._api_ops_secret:create_key",
        summary="Mint a key",
        params=(ApiField("name", "string", True, "Key name"),),
        secret_fields=("token",),
    ),
)
PLUGIN = build_plugin("vault", "Vault API", "1", OPERATIONS)
MINTED = []
STORE = InMemoryIdempotencyStore()


def create_key(call):
    token = f"secret-{len(MINTED)}"
    MINTED.append(token)
    return {"id": f"k{len(MINTED)}", "name": call.params["name"], "token": token}


def caller(request):
    if request.headers.get("Authorization", "") != "Bearer owner":
        return None
    user = SimpleNamespace(username="o", pk="o", is_authenticated=True)
    return ApiCaller(user=user, scopes=("*",), via="token", token_id="owner")


REF = ApiPluginRef(name="vault", target="tests._api_ops_secret:PLUGIN", distribution="")
urlpatterns = api_urlpatterns([REF])
