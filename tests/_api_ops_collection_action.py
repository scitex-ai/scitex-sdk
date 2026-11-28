"""A leaf whose collection action is declared AFTER its item ``get``, plus a host."""

from types import SimpleNamespace

from scitex_sdk.app.api_exec import ApiCaller
from scitex_sdk.app.api_ops import ApiOperation, build_plugin
from scitex_sdk.app.api_plugin import ApiField, ApiPluginRef
from scitex_sdk.app.api_serve import api_urlpatterns

OPERATIONS = (
    ApiOperation("boxes", "boxes", "get", f"{__name__}:get_box"),
    ApiOperation(
        "boxes",
        "boxes",
        "validate",
        f"{__name__}:validate_box",
        item=False,
        read_only=True,
        params=(ApiField("name", "string", True),),
    ),
)
PLUGIN = build_plugin("boxes", "Boxes", "1", OPERATIONS)
REF = ApiPluginRef(
    name="boxes", target=f"{__name__}:PLUGIN", distribution="scitex-boxes"
)


def get_box(call):
    return {"id": call.id}


def validate_box(call):
    return {"name": call.params["name"], "available": True}


def caller(request):
    user = SimpleNamespace(username="alice", pk="alice", is_authenticated=True)
    return ApiCaller(user=user, scopes=("*",), via="token", token_id="t")


urlpatterns = api_urlpatterns([REF])
