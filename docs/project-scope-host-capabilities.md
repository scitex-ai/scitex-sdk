# Host scope capabilities

A scoped project provider implements `current_scope(request)` and
`remember_scope(request, selection)`. Its optional
`user_scope_disabled_reason(request)` returns a nonempty reason to keep
All projects visible but disabled. Individual `ProjectEntry` values carry
`disabled=True` and `disabled_reason` for unavailable project choices.
The SDK listing view rejects both disabled kinds on POST.

The host can implement `project_provider_url(request, base_url)` to carry
app context in a shared provider endpoint. Both the canonical provider meta
tag and the project picker call this hook, including explicitly supplied
URLs. The host must apply its own explicit operational policy, preserve
project access checks, and never treat app context as authorization.
Calls without a request retain the original provider URL.

For scoped hosts, project picker tags advertise All projects and defer
availability to the server reason. Legacy project-only providers retain
their existing behavior. Picker CSS and JavaScript use `app_static`
content versions to avoid stale cached capability UI.

Evidence: `tests/scitex_sdk/ui/templatetags/test_scitex_project_picker.py`
checks matching meta/picker context, default scoped opt-in, legacy URLs,
and content-versioned assets. No transport or TypeScript change is needed;
the existing HTTP transport retains the configured URL for GET and POST.

Leaf manifests declare `scope_capabilities: {"user": true, "project": false}`
independently of storage `scope`. `ScitexAppConfig.scope_capabilities`
validates both literal booleans; omitted declarations make no support claim.
Hosts may restrict this support, never enable undeclared operations.
Optional `scope_capability_reasons` maps disabled kinds to explanatory text.
The generated starter explicitly declares user-only support because its
backend renders a user workspace and implements no project resource operations.
A leaf adding project operations must change its own declaration and tests.

Scoped host provider meta tags include `data-scoped-protocol="true"`.
`hostProjectProvider(document)` preserves that explicit host advertisement
through the shared HTTP transport, so manual SDK consumers receive disabled
All/project options too. An explicit `allowUserScope: false` still opts out;
metadata alone does not force a picker into a user-only app. The server GET
remains authoritative about protocol availability and disabled reasons.

Host shells must delegate provider metadata to the SDK tag, including mounted
app context and protocol advertisement. Repeated identical declarations in
a composed host/leaf document emit once; conflicting authorities raise.
Deduplication lasts for one outer Django template render, never a request
or later document.


## Standalone projects

Pass the parent directory of the local projects as `project_root` to
`run_standalone`. It defaults to the launcher working directory. The SDK
configures the project picker and storage from that one root, and serves
the picker list and selection endpoint. Project folders are direct
non-hidden children of the root. The picker remembers a selection and
`scitex_sdk.host.project_access(request)` authorizes access to that folder.

The launcher configures these defaults when it sets up Django. An
application with its own Django settings configures its own providers and
can serve its picker with `scoped_project_listing_view`. Standalone is single-user. Its project picker works without a login.
Hosted apps use the project and storage capabilities supplied by their host.


## Who is asking

`project_access(request)` tells an app three things about the person:

| Field | What it says | What it is for |
| --- | --- | --- |
| `can_write` | may change the project | the only answer to "may this be written?" |
| `role` | `"view"`, `"comment"`, `"edit"`, `"manage"` or `"owner"` | what the app shows |
| `is_guest` | the account was only invited to shared projects | what the app shows |

An app may show a guest the published articles only, and a reader the drafts too:

```python
project = project_access(request)
articles = published if project.is_guest else published + drafts
```

A guest can have the role `"edit"`, so ask `can_write` before writing, never the
role: `project_access(request, write=True)` does it.

A host gives both through its `SCITEX_PROJECT_STORAGE` with two methods,
`project_role(project_id, request)` and `is_guest(request)`. Both are optional.
Without them `role` is `"view"` and `is_guest` is `False`, also for somebody who
may write. A role the SDK does not know becomes `"view"`. When a method fails,
the app gets `CapabilityUnavailable`, as when `can_write` fails. On a developer's
own machine the role is `"owner"`.

## Files in a project

A project belongs to its user, whose own programs may change it while an app
works in it. `scitex_sdk.files_below` opens every folder from the project root
on, name by name, without following a link, and works on what it opened:

```python
from scitex_sdk.files_below import append_below, read_below, write_below
from scitex_sdk.host import project_access, require_storage_write

project = project_access(request, write=True)
require_storage_write(request, project, incoming_sizes=[len(data)])
write_below(project.root, "paper/main.tex", data, parents=True)
append_below(project.root, "paper/log.txt", "saved\n")
data = read_below(project.root, "paper/main.tex")
```

The file name may come from a request: an absolute name, `..`, a link or
anything but a regular file is an `AccessError` (403), a missing file a
`FileNotFoundError`. Permission and quota are asked separately, as above.

### Saving without overwriting others

`write_below` replaces whatever is there. When several people, programs or tabs
can have the file open, give its version out with the content and take it back
with the save:

```python
from scitex_sdk.file_versions import (
    FileBusy, FileChanged, file_busy_body, file_changed_body, save_below, update_below,
)

try:
    version = save_below(project.root, name, data, expected=body["version"])
except FileChanged as changed:   # 409, nothing was written
    return JsonResponse(file_changed_body(changed), status=changed.status)
except FileBusy as busy:         # 503, another save did not end within 2 s
    return JsonResponse(file_busy_body(busy), status=busy.status)
```

The version is `sha256:<hex>` of the file's bytes (`file_version`,
`version_below`), `none` without a file. `combined_version` makes one version of
several files. For a list that many add to, `update_below(root, name, change)`
reads the newest state, changes and writes it under the same lock. The lock is
`flock` on the file's folder: on a network file system it may keep apart only
the processes of one machine.

In the page, `FileSaving` does the other half (`docs/ui/file-saving.md`).
`person_word(user)` gives the word under which it keeps unsaved text in the
browser.

Prove it for the app's own addresses with
`scitex_sdk.testing.saving.assert_second_save_is_refused`.

## Reading PDFs in a host

PyMuPDF does not support threads, and a site often answers every request in a
thread of one process. Two that read PDFs at the same moment can end the process
for everybody. Everything that uses PyMuPDF therefore takes a turn:

```python
from scitex_sdk import turns

try:
    with turns.pdf():
        image = _page_image(data, 3)  # opens, renders, closes, returns bytes
except turns.PdfBusy as busy:         # 503, not free within 10 s
    return JsonResponse(turns.pdf_busy_body(busy), status=busy.status)
```

- No PyMuPDF object may leave the block, not even as a name that is still set
  after it. Do the work in a function of its own and return bytes, text or
  numbers.
- Never hold the turn while waiting for a model or the network. Take one turn
  per page and open the document again in each, which costs little:

  ```python
  for number in range(pages):
      with turns.pdf():
          image = _page_image(data, number)
      answers.append(ask_the_model(image))  # the turn is free here
  ```

  A turn held longer than 5 seconds is named in the log with its file and line.
- With FigRecipe's turn for drawing: one after the other, else drawing outside
  and PDF inside, never the other way round.
- In async code run the whole function in a worker thread
  (`asyncio.to_thread`, or `sync_to_async(..., thread_sensitive=False)`) and
  never `await` inside the block.
- `scitex_sdk.testing.pdfs.pdfs_only_in_turn("my_app")`, in a fixture for the
  whole test suite, fails a test when the app opens a PDF without the turn.

## The app builder in a host

`scitex_sdk.host.is_hosted()` is true unless `SCITEX_APP_MODE` is
`"standalone"`. In a host the builder (`scitex_sdk.creator.urls`) needs
`SCITEX_PROJECT_PROVIDER`, `SCITEX_PROJECT_STORAGE` and `SCITEX_STORAGE_GATE`;
without them it answers 503 and writes nothing. `SCITEX_HOST_URL`, the public
address of the host, turns on publishing and dev-install to that host.
