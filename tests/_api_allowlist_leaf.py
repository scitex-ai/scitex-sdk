"""A leaf with two read operations, for the host's per-operation allowlist tests.

``gate.papers.list`` is the operation a host opts in; ``gate.drafts.list``
is the one it leaves out. Both are ordinary, valid declarations, so the
only thing keeping the second off the wire is the host's allowlist.
"""

from scitex_sdk.app.api_exec import ApiPage
from scitex_sdk.app.api_ops import ApiOperation, build_plugin

OPERATIONS = (
    ApiOperation("gate", "papers", "list", f"{__name__}:list_papers", paginated=True),
    ApiOperation("gate", "drafts", "list", f"{__name__}:list_drafts", paginated=True),
)
PLUGIN = build_plugin("gate", "Gate API", "1", OPERATIONS)


def list_papers(call):
    return ApiPage([{"id": "p1"}], has_more=False, total=1)


def list_drafts(call):
    return ApiPage([{"id": "d1"}], has_more=False, total=1)
