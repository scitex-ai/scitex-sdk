# Changelog

All notable changes to `scitex-sdk`.

## [Unreleased]

## [0.5.44] - 2027-01-02

### Added

- Standalone network binds require a startup access code. The project picker and local storage share one project root.
- A shared Django error page gives browser visitors a message and a way back while preserving API responses.
- Per-project endpoint clearance gives the Hub and apps one send decision. A missing rule denies the send.
- Project file audience rules keep members-only files from invited guests and require an explicit guest grant. Published files under `.scitex` require a plain path grant below that directory.

## [0.5.43] - 2026-12-31

### Added

- `ApiOperation(reads=(...))` / `ApiRoute.reads`: an operation can say which
  places of the project it reads, for example `("data/surveys",)`. `()` means
  only files that its arguments name by their path; `None`, the default, means
  that it does not say. A path outside the project is refused when the
  operation is declared. The value is kept in the inert descriptor; a plugin
  that does not use it writes the same descriptor as before.

### Fixed

- Ship the upstream license and notice files for vendored Monaco Editor, xterm.js, and the xterm fit add-on.
- The API refuses a number that a field cannot hold, and names the field and the
  value. A decimal number sent to a field declared `integer` was cut without a
  word: an app asked for 10.7 calculated with 10. Infinity and NaN, also in a
  `number` field, are refused with status 400; some of them ended as an error
  500, others reached the app. 10.0 stays 10.

## [0.5.42] - 2026-12-25

### Added

- `scitex_sdk.grades.use_places(provider)`: a host names once, at start-up,
  where all its apps keep confidential material. An app that calls `check` or
  `set_grade` itself then keeps the places of every other app, too. While the
  host cannot say it, every material counts as the highest grade. Without the
  call nothing changes.

### Fixed

- The filter field shows its keys (`Ctrl+K`, `Esc`) only where there is a keyboard:
  not on a phone and not where a finger is the pointer.

## [0.5.41] - 2026-12-25

### Fixed

- `scitex-sdk app validate` passes an app that `scitex-sdk app init` has just
  made, for the project's folder and for the package inside it. It finds the
  package by its `manifest.json`. Apps that keep everything in one folder are
  checked as before.
- The check of `index.html` accepts the page the maker writes, which extends
  `scitex_sdk/app/app_shell.html`. `global_base.html` stays accepted for older
  apps.
- `scitex-sdk app publish` and `install-dev` take the project's folder as well.

## [0.5.40] - 2026-12-25

### Added

- A new app gets `frame.html`: the page a Hub shows for a private app, in a
  sandboxed frame, with values only. Its `views.py` can be loaded without
  Django. Belongs together with the SciTeX Hub release that shows a person's
  app as data: with an older SDK a new app shows a sentence there instead of its page.
- `ui/ts/app/file-saving`: an editor saves without overwriting what somebody
  else changed meanwhile. A line above the text says who changed the file and
  offers to compare, to keep a copy or to take the other text, and unsaved text
  stays in the browser per account. For apps that save while typing and apps
  that save on command. English and Japanese. See `docs/ui/file-saving.md`.
- `MonacoDiffEditor` takes `theme: null` and then leaves the theme of the page
  as it is.
- `scitex_sdk.host.person_word(user)`: an opaque word for one account, for what
  a page keeps in the browser.

### Fixed

- `MonacoDiffEditor` shows the differences. They were never computed in a
  bundled app, because the editor's worker never answered, and without the
  toolbar the editor had no height. The computation runs in the page now, and
  Monaco notes this once in the console.
- Ordinary editors stay as they were: word suggestions from the text, links and
  boxes around unusual characters come from the same worker and stay off unless
  an app asks for them (`MONACO_QUIET_OPTIONS`).
- `destroy()` of a Monaco editor or comparison ends following the page's theme.
  All editors share one observer, so a comparison opened later no longer
  overrules a theme of the app at the next change between light and dark.
  `setupMonacoThemeObserver` and `setupMonacoTheme` return the function that
  ends it.
- CI: the Python and frontend checks run on GitHub's own machines when the organization
  variable `CI_CHECKS_RUNS_ON` says so. Releases stay on our runners.

## [0.5.39] - 2026-12-25

### Added

- `scitex_sdk.host.ProjectAccess` says who is asking: `role` (`"view"`,
  `"comment"`, `"edit"`, `"manage"` or `"owner"`) and `is_guest`, an account that
  was only invited to shared projects. Both are for what an app shows, for
  example drafts to readers and not to guests. `can_write` stays the only answer
  to whether somebody may write. A host gives them with the optional methods
  `project_role` and `is_guest` of its project storage. With a host that has
  neither, nothing changes.

### Fixed

- The shared filter field on a phone no longer makes Safari zoom the page. Its
  text is 16px there, as in the project picker.
- The button that clears the shared filter field stays under the pointer. The
  keyboard badge changed its width at the click, and the click missed.
- The check of filter fields also sees a mount with a value, for example
  `data-stx-filter-field="true"`. The page mounted it, the check passed over it.
- A GUI starts on an IPv6 address: `scitex-sdk gui serve --host ::1`, and the
  same for every app that uses `serve_gui` or `run_standalone`. It said that the
  port is in use. The printed address has the brackets a browser needs.
- `scitex-sdk --help`, `app --help` and `ui --help` no longer promise a
  `config.yaml`. No command reads one.
- `scitex-sdk ui lint --help` names the option `--treat-as-scitex-ui` as it is.
- The guides for apps use `scitex-sdk app install-dev`. The old spelling
  `dev-install` only ends with an error. The guide of the standalone mode names
  the present modules, settings and requirements. The migration guide says what
  to write in `INSTALLED_APPS`.
- The guide of the React bridge shows `unmountReactApp(container)`. Without the
  container, an app that leaves removes the app that came after it.
- The app builder on a developer's own machine uses the whole width. An empty
  file tree and an empty viewer stood beside the form.
- The cloud files (`get_files` with `SCITEX_API_TOKEN`) work with SciTeX Hub. A
  JSON file was read as empty and an image as damaged bytes, writing a text was
  refused, and listing found nothing. `rename` and `copy` read the file the same
  way, so `rename` could leave a damaged file and delete the good one. `rename`
  no longer writes over a file that is there, and a `#` or `?` in a name is part
  of the name.
- `exists` on a cloud file answers `False` only for a missing file. A refused
  token, a server error or a lost connection is raised. It was `False` too, so a
  program could take an existing file for a missing one.
- The assistant sends a name of its own (`User-Agent: scitex-sdk-assistant`).
  Some services refuse Python's standard name, for example Groq.
- App builder: a field of the wrong type is refused with an explanation. The
  text `"false"` for `overwrite` counted as yes and replaced the app's files.
- The MCP tools that show a skill page show the pages that the list names.

### Changed

- The guide of the files SDK says that a directory alone does not choose local
  storage when an API token is set, and how to choose it.

## [0.5.38] - 2026-12-24

### Added

- `scitex_sdk.turns`: `with turns.pdf():` lets one thread of the process use
  PyMuPDF at a time, in the order of arrival. PyMuPDF does not support threads,
  so two requests that read PDFs at the same moment could end the process. Who
  waits longer than 10 seconds gets `PdfBusy` (503); `pdf_busy_body` makes the
  answer, in English or Japanese. A turn held longer than 5 seconds
  leaves a warning in the log with the line that took it.
- `scitex_sdk.testing.pdfs.pdfs_only_in_turn(package)`: a guard for an app's
  test suite. A test fails when the app opens a PDF without the turn.

## [0.5.37] - 2026-12-24

### Added

- `scitex_sdk.file_versions`: saving without overwriting somebody else's change.
  `file_version` is the fingerprint of a file's bytes; `save_below(root, name,
  data, expected=...)` writes only when the file still has that version and
  raises `FileChanged` otherwise; `update_below(root, name, change)` reads,
  changes and writes the newest state. Both lock the file's folder and raise
  `FileBusy` after 2 seconds. `file_changed_body` makes the body of the 409
  answer, in English or Japanese.
- `scitex_sdk.testing.saving.assert_second_save_is_refused` and
  `scitex_sdk.testing.looking.assert_looking_changes_nothing`: two tests an app
  runs on its own addresses. The first opens a file twice and saves twice, the
  second visits every address as somebody who may only look.
- `scitex_sdk.grades.set_grade(..., only_if_ungraded=True)` writes only when no
  rule grades the path yet, asked under the lock, and answers `None` otherwise.
  An app that opens a file nobody has graded no longer lowers the grade that a
  person sets at the same moment.
- Manifest field `look_only` (true or false, default false), also as
  `ScitexAppConfig.look_only`: opening a page of the app changes nothing and
  every action asks for the right to write.

### Fixed

- `scitex_sdk.grades.set_grade` keeps every rule when several processes set
  grades at the same moment. A rule could get lost, or the call failed with
  `FileNotFoundError`. When the lock is not free within 2 seconds it raises
  `FileBusy` and the rules stay as they were. It no longer follows a link at
  `.scitex` or `.scitex/grades.yaml`, and needs a POSIX system.

## [0.5.36] - 2026-12-24

### Added

- `scitex_sdk.origins.origin_of(root, name)`: the recorded origin of a project
  file, for a source line that a program writes, for example under a chart. A
  publisher and address hold only for the file that was fetched, and only while
  its checksum is the recorded one; a person's statement holds for its folder.
  Otherwise there is none.

## [0.5.35] - 2026-12-24

### Fixed

- An app's alert banner starts below the host's header (`--site-header-height`). It lay
  behind it, so messages such as "not saved" could not be read.

## [0.5.34] - 2026-12-23

### Added

- `scitex_sdk.files_below` reads, writes, appends to and removes a file below a
  folder, reached name by name without following a link (`read_below`,
  `write_below`, `append_below`, `exists_below`, `remove_below`,
  `make_folder_below`, `open_file_below`, `open_folder_below`). A write is one
  step: a reader sees the old file or the new one. POSIX systems only.
- `scitex_sdk.host.is_hosted()`: whether a host's users are served, or one
  developer on their own machine (`SCITEX_APP_MODE = "standalone"`, which the
  launcher sets). Without a mode it is a host.

### Changed

- In a host the app builder works inside a project of the signed-in user. A new
  app is a new folder of the picked project, named after the app; validating,
  publishing and dev-installing take a folder of the project (`app_dir`) and an
  optional `project`. Apps are sent to the host's own address, which the host
  names with `SCITEX_HOST_URL`, with the token the user typed; without that
  setting the page offers no publishing. `target_dir`, `overwrite` and
  `server_url` are for local use, where nothing changes. An own Django project
  that mounts the builder for one developer sets `SCITEX_APP_MODE = "standalone"`.
- The app builder reads a body only when it is sent as `application/json`.
- A saved chat session belongs to the user who made it, and the session views
  answer for that user's sessions only. In a host they need a signed-in user, and
  a change made with a browser session needs its CSRF token. **Hosts that install
  `scitex_sdk.app._chat` run `migrate scitex_app`** (`0002_chatsession_owner`, one
  text column). Older sessions have no owner: a single-user process goes on
  showing them, a host does not.

### Fixed

- The name, description and icon of a new app may hold any characters: every
  generated Python, TOML, HTML and TypeScript file keeps them and stays valid. The name
  of its module is letters, digits, `_` and `-`.
- File names, tool names and messages are shown as text in the chat, its settings,
  the file trees, the context menus, the package list and the element inspector.

## [0.5.33] - 2026-12-23

### Added

- An app declares what it makes in a project (`scitex_sdk.made.Made`,
  `build_plugin(..., made=[...])`), so that a host can offer to start over and
  keep the user's sources. A host takes only what is declared; `edited`,
  `published` and `keep` say what to tell the user, what to leave unless picked,
  and what has to stay. An app without `made` works as before. A host that reads
  the installed declaration (`scitex_api.json`) of an app with `made` needs this
  version too.

### Fixed

- `scitex-sdk mobile create` takes `--yes`/`-y`, as every command that writes does.
- `grades.use_levels()` refuses an id that a host's API could not carry as a value
  (`staff-only`; write `staff_only`) and one made of digits only, which would be
  taken for a step. A host heard of the first only when its API was built.

## [0.5.32] - 2026-12-23

### Added

- An operation says which language model it used and how many tokens
  (`scitex_sdk.app.api_tier.note_use`). The meter event of every call now names
  the project and the models used (`project`, `model_use`). Both are
  information only; no limit or price follows from them.
- `scitex_sdk.app.api_metrics`: `FileMeter` writes one JSON line per call, for an
  app that runs without a metering host; `month_summary` adds a month up per
  operation. A model without a price makes the cost unknown, never a guess.
- Confidentiality is one scale from 1 to 8, the same on every host, and step 1 may
  go to anyone (`scitex_sdk.grades`). An AI's clearance is its threshold on it. A
  host names the steps it uses with `use_levels()`, in its own words and languages;
  without that there are `public` (1), `internal` (4) and `confidential` (8) as
  before. `lowest()`, `unmarked()`, `highest()`, `levels()`, `level_name()` and
  `level_at()` say what is in force. A level the host does not know opens nothing.

### Changed

- `grades.rank()` gives the step (1, 4, 8) instead of the position (0, 1, 2), and a
  refusal names the levels in the reader's words (「機密」, not `confidential`).
- `from scitex_sdk.grades import GRADES` keeps the levels of that moment; call
  `levels()` instead. `GRADES`, `DEFAULT_GRADE` and `FAIL_CLOSED_GRADE` are no longer
  part of `import *`.

## [0.5.31] - 2026-12-23

### Added

- `scitex_sdk.numbers_in_text` reads the numbers of a Japanese or English text
  (`find_numbers`: 1万4,008台, 38,260百万円, △6.8%, 1.2 million) and says when two
  are the same value, also when one is rounded (`same_value`), so that a host can
  hold what an AI says against what it was given.
- The app shell says under the chat input that an AI's answer may contain errors
  and that the source of important numbers should be checked.
- `scitex-sdk mobile create` writes ready-to-build iPhone and Android projects
  around an app's web address; an app can change them with files in `_mobile`.

### Fixed

- The app shell no longer loads its icons from cdnjs. Font Awesome 6.5.0 is part
  of the package. When cdnjs did not answer, no script of an app's page ran, and
  an app opened without internet had no icons.

## [0.5.30] - 2026-12-23

### Fixed

- Shared tables show and save every cell exactly as the file says:
  "2026-01-01", "3 mg", "007" and 0.00001 are no longer turned into 2026, 3, 7
  and 0.0000, and a header with a comma is quoted when a table is saved.
- Shared viewers always show file names, messages, diagrams and the Markdown
  preview's text as text, whatever characters they contain; raw HTML in a
  Markdown file is shown as written.

## [0.5.29] - 2026-12-23

### Added

- New `scitex_sdk.grades`: one rule for which AI may receive a project's
  material (`public` < `internal` < `confidential`), for hosts and apps alike.
  Rules in `.scitex/grades.yaml`, a source's own record (only ever stricter),
  places an app declares (`build_plugin(..., places=[Place("data/surveys",
  "confidential")])`), links by both ends, and folders by everything they hold.
  PyYAML is now a core dependency.
  A host has to run this version before an app declares places: an older SDK
  refuses a descriptor that carries them.

## [0.5.28] - 2026-12-23

### Added

- `ApiField` takes an optional `label`, the field's short name for people. It
  is the property's `title` in the JSON Schema (MCP tools and OpenAPI) and part
  of the catalogue's parameter rows, so a host can show it beside a value.

## [0.5.27] - 2026-12-17

### Changed

- **Behaviour change:** `localized()` now follows the language the host
  activated for the request (for example the hub's deployment default) when
  there is no `?lang=` choice or saved cookie, before falling back to the app
  default. Regional codes such as `ja-jp` resolve to `ja`; unsupported host
  languages are ignored. A standalone app that installs Django's
  `LocaleMiddleware` now honours the browser's `Accept-Language` header when
  no `?lang=` or cookie is set, where it used to show the app default.
  Without that middleware the project's `LANGUAGE_CODE` setting is used if it
  is a supported language. To keep a fixed default, leave `LocaleMiddleware`
  out and set `LANGUAGE_CODE` to the app default.

## [0.5.26] - 2026-12-16

### Fixed

- `ApiClient.call()` and `scitex-sdk api call` no longer guess a method
  when the host's operation catalogue cannot be read (a 5xx, or an edge
  login page in place of JSON). An operation off the CRUD verbs, such as
  `hub.users.me`, used to be sent as `POST` and answered 405; it now raises
  `ApiCallError` (`api.catalog_unreadable`) without sending a request, and
  the next call reads the catalogue again. A host that serves no catalogue
  (404) still falls back to the grammar.
- Only writes (`POST`, `PUT`, `PATCH`, `DELETE`) carry a JSON body and an
  `Idempotency-Key`; every other declared method sends its inputs as query
  parameters.

## [0.5.25] - 2026-12-16

### Added

- One URL grammar a person can read at a glance, checked for every host:
  a package named `scitex` or `scitex-*` is refused (API-R007), and a
  resource ending in `ss` is refused as singular (API-R003). New warning
  rules (layer W, never refuse a mount) are reported by
  `api_rules.grammar_warnings(ops)` for a host's CI: package is a known
  short product name (API-R008), resource segments are whole plural words
  (API-R009), an action is one canonical verb (API-V006), and common fields
  wear one name (`id`, `created_at`, `updated_at`, `project`, `q`, `limit`,
  `cursor`; API-F006).
- The API catalogue carries a `grammar` section (URL pattern, product
  names, CRUD verbs, actions in use, shared fields, operation id, scope and
  MCP tool patterns), so `/docs/api/catalog.json` and documents built from
  it state the grammar.

## [0.5.24] - 2026-12-15

### Added

- v1 API rate limits are visible before a 429: every response after the
  limiter (successes and problems) carries the IETF draft headers
  `RateLimit-Policy` (every window of the caller's class, e.g.
  `"per_minute";q=120;w=60, "per_day";q=10000;w=86400`) and `RateLimit`
  (the tightest window, e.g. `"per_minute";r=118;t=30`).
  `TierRateLimiter.check` returns a `RateLimitState`; a host limiter that
  returns nothing keeps working. Limits stay per key for keyed callers and
  per client IP (IPv6 /64, through `SCITEX_API_CLIENT_IP`) for anonymous ones.
- `SCITEX_API_RATE_BUCKETS` accepts a `per_hour` window (3600 s) besides
  `per_minute` and `per_day`, with the same headers and 429.
- Hosted MCP answers the same rate-limit headers on `tools/call`, names the
  state in `_meta.rate_limit`, and a refused call is an `isError` result with
  the `api.rate_limited` problem, `_meta.retry_after` and `Retry-After`.
- Hosted MCP write tools accept an optional `idempotency_key` argument (for
  clients that cannot set `_meta.idempotency_key`); a retry with the same key
  replays the first answer. Writes without one still run.
- `ApiClient.call` and `scitex-sdk api call` resolve an operation id off the
  CRUD verbs through the host catalogue (`/docs/api/catalog.json`): declared
  actions take their method and path from it, and an item id in place of the
  verb reads that item, so `hub.users.me` is `GET /api/v1/hub/users/me`.

### Changed

- A host now opts in each leaf API operation it serves: `SCITEX_API_ENABLED_OPERATIONS` lists
  operation ids or fnmatch patterns (`scholar.papers.list`, `stats.*`). **Default deny**: a
  plugin from a trusted distribution exposes nothing until its operations are listed, so a leaf
  declaring a new operation no longer widens a host's API by itself. `admitted_plugins()` returns
  each plugin restricted to its enabled operations, so REST, hosted MCP (`tools/list`,
  `tools/call`), the catalogue and OpenAPI all agree; an operation left out answers 404 like an
  undeclared route. Plugins a host admits by explicit ref (its own dock) are not filtered.
  Upgrading hosts: set `SCITEX_API_ENABLED_OPERATIONS = ("*",)` to keep the previous behaviour.
  `api_serve.NOT_ENABLED` names, per plugin, the declared operations that are not enabled.

### Fixed

- A key without the operation's scope is refused with 403
  `api.insufficient_scope` before any request requirement, so a read-only key
  posting a write no longer sees 400 `api.idempotency_key_required` first.
- A project-scoped API operation (REST and hosted MCP) that names a project the
  caller cannot reach now answers 404 `api.unknown_project` (RFC 9457) with
  `parameter: "project"` and a detail naming the value, instead of the generic
  `api.not_found` "not found". A host provider may list the identifier forms
  it accepts (`identifier_forms`); they appear in the detail and as
  `accepted_forms`. Absent and not-yours remain the same answer.
  `scitex_sdk.host.ProjectNotFound` is what `project_access` raises for it, and
  `scitex_sdk.app.api_exec.unknown_project` builds the same problem for a
  host's own project lookups.
- A project token is held to its own project after the host resolves the
  reference, so any identifier the host accepts for that project (an alias or
  an immutable uid) passes; every other project is still a 403.

## [0.5.22] - 2026-12-14

### Fixed

- The element inspector threw `Cannot read properties of undefined (reading 'toLowerCase')` on a keydown event without a `key` (password-manager autofill, synthetic events), so pages showed "Something on this page failed to load" on every load. Such an event is now ignored.

## [0.5.21] - 2026-12-13

- Release: pushing a version tag `vX.Y.Z` on the current main commit now
  publishes to PyPI. The tag must be the exact main commit and match the
  package version, and the tests, frontend and artifact gates must pass before
  the trusted-publishing (OIDC, `pypi` environment) job runs. The separate
  operator `workflow_dispatch` is no longer required; a dispatch from main
  remains available to re-run the release of an existing tag.
- Publishes the 0.5.20 content (the immersive contract), which the 0.5.20
  tag built and tested but did not publish under the previous dispatch gate.

## [0.5.20] - 2026-12-13

- The immersive contract (`docs/ui/immersive-contract.md`): an app that needs
  the whole screen sets `data-stx-immersive` on `<html>`; the app header hides
  until the app clears it, and the host hides its own chrome the same way.
  Live Paper uses it for its full-screen view and while a phone reader scrolls
  the paper down.

## [0.5.19] - 2026-12-13

- Require every app page to show the shared AppHeader with the project picker as its
  top row. `scitex-sdk app validate` reports a page without it as an error, and the
  project audit reports it as `PS-SDK-APP-HEADER`. Host-native Hub modules are not
  part of the repository audit.
- Keep the shared app header to one row on phones: the title, the project picker
  and the actions now share a 52px row instead of stacking into three rows. The
  version badge is hidden on phones, long titles and project names truncate, and
  header controls keep the 44px touch minimum as their outer size. Desktop is
  unchanged.
- `TierRateLimiter` accepts a `clock`, the time source its fixed rate windows
  align to (default `time.time`). The rate-limit tests now place their calls in
  one window, so they no longer fail when a run crosses a minute boundary.
- Add the standard Django app header template with the SDK project picker
  and an optional navigation pattern for nested pages.
- Add a button for app API documentation when the host provides a URL.
- Limit the SDK's browser speech fallback in chat and terminal playback to
  voices marked as on-device.

## [0.5.18] - 2026-12-10

- Check explicitly configured vLLM routes with the official health and model-list APIs and show the result beside the AI destination.

## [0.5.17] - 2026-12-10

- Show the configured or planned AI destination and the latest request outcome in the shared assistant panel.

## [0.5.16] - 2026-12-10

- Enable SDK-owned AI chat in standalone workspace apps. The assistant shows the provider, model and API endpoint before sending.
- Reject stale destination confirmations and provider redirects. Configure the standalone provider, model and API base explicitly through `SCITEX_APP_LLM_*`.

## [0.5.15] - 2026-12-09

- Check standalone server processes without interrupting them on Windows. The
  next status check clears stale state after the server exits.

## [0.5.14] - 2026-12-09

- Add a shared, opt-in English and Japanese switch for SciTeX GUIs. The SDK
  remembers the selected display language while keeping the current route and
  query options. Each app continues to provide its translation catalogs.
- Follow the operating system's light or dark appearance in standalone shells.
- Limit keyboard zoom shortcuts to the active zoomable pane.

## [0.5.13] - 2026-12-08

- Add a concrete command example to `scitex sdk api call --help` so
  users can test an operation and the umbrella CLI audit can verify the help.

## [0.5.12] - 2026-12-07

- `scitex_sdk.host.download_link(request, project, paths, *, filename=None)`
  and `DownloadLink(url, expires_at)`: a host capability for an API operation
  that hands out file bytes. One path is one file; a list is one zip named
  `filename`. The SDK refuses (403) a path outside the project, reached
  through a link, or not a regular file before the host is asked; the host's
  provider (`SCITEX_DOWNLOAD_LINKS`) signs a short-lived link and streams the
  bytes with their content type and an attachment `Content-Disposition`, so
  the operation stays JSON and an MCP tool (decision "Files"). A link off the
  host or over plain http is refused.

## [0.5.11] - 2026-12-07

- The API registration rule (provider and dispatcher), written once:
  `app/_skills/scitex-app/25_api-registration-rule.md`, rules API-P001..P005
  in `docs/design/api-contract-v1/01-rules.md`. Each package provides its own
  operations through `scitex.apis`; a host only aggregates them.
- `api_docs_path(dist[, operation_id])` and `skill_docs_path(dist[, ns,
  name])`: one docs URL shape for APIs and skills, keyed by the providing
  distribution (`/docs/api/<dist>/...` beside `/docs/skills/<dist>/...`).
  Catalogue entries and packages carry `docs_path`; the catalogue names each
  example's language (`example_languages`).
- `unserved_operations(actions, index)`: the manifest operations a host does
  not serve (the check a host runs over every app).

## [0.5.10] - 2026-12-07

- `ApiClient` (and `scitex-sdk api call`) sends `User-Agent: scitex-sdk/<version> python/<x.y>`. urllib's default `Python-urllib/3.x` is refused with a 403 by the edge firewall in front of scitex.ai before the request reaches the API, so every documented Python and CLI example failed there.

## [0.5.9] - 2026-12-07

- `scitex_sdk.app.api_catalog`: the API catalogue of a host, derived from its
  operations (schema `scitex.api-catalog/1`). Each entry carries method,
  path, auth, parameters and copyable curl / Python / CLI / MCP examples.
  `page_operations` is the one rule for which operations belong to an app's
  pages: manifest `actions[].operation` first, then the API package named
  like the app.
- The manifest validator checks an optional `actions` list.
- `ApiClient().call("<package.resource.verb>", ...)`
  (`scitex_sdk.app.api_client`) and `scitex-sdk api call <operation_id>
  -p key=value` call any operation of a host by id (stdlib only; key from
  `$SCITEX_API_KEY`).

## [0.5.8] - 2026-12-07

- `pdf-viewer` page work no longer stalls a scroll. A page's text layer is
  built detached and attached once: PDF.js measures every text run with
  `measureText`, and Chromium brought the whole document's style up to date
  before each measurement while the runs were being appended to the live
  page, so a ~700-run page cost ~700 style recalculations (0.4-0.7 s per page
  in single tasks on a 4x-throttled phone; now ~30 ms of measurement). The
  runs reach PDF.js in batches of 48 with a yield between them, and a scroll
  holds the remaining batches, and the next raster chunk of a page caught
  mid-render (`onContinue`), until it rests. Measured on a 16-page paper:
  main-thread time after a jump 3.6 s -> 1.8 s, longest task 677 ms -> 175 ms.
- `pdf-viewer` creates a page's pen overlay canvas only once pen input
  (`setInteractive(true)`) or a mark on that page needs it; read-only viewers
  no longer carry an empty page-sized canvas per page.

## [0.5.7] - 2026-12-07

- `pdf-viewer` renders pages lazily, so a long paper scrolls smoothly. Every
  page gets a sized mount at once and reports it through the new
  `onPageLayout` hook, so page jumps and anchors reach any page. Rasters and
  text/link layers are drawn only for pages within half a viewport of the
  visible area, nearest first, and are released when they scroll away
  (`onPageRender` fires on each render, so attach overlays there).
  `setScale`/`fitWidth` resize the mounts in place instead of emptying the
  container, so the reading position survives a zoom. Pass `eager: true` to
  render every page up front, for example for printing or export (#199).
- `pdf-viewer` pages are sharp on high-density screens: the page canvas is
  rendered at the device pixel ratio (up to 3x and 16 M pixels per canvas)
  instead of being upscaled. New `fitContentWidth()` fits the page's text
  block, not the whole sheet, to a narrow pane, so text on a phone is readable
  without sideways scrolling (#198).

## [0.5.6] - 2026-12-04

- `scitex_sdk.host.store_access(request, project_id)` refuses a non-`str`
  project reference with a `TypeError` naming the expected form (the
  `ProjectAccess.id` from `project_access`, e.g. `"owner/slug"`), before any
  provider is reached. A database primary key used to crash inside the host's
  provider with `AttributeError` (#195).

## [0.5.5] - 2026-12-03

- Manifests may declare what an app opens, so a host can offer one "Open
  with" menu instead of a button per app: `"opens": {"projects_with": [...],
  "file_extensions": [...], "file_param": "..."}`. `validate_manifest`
  rejects an unknown key or a malformed value; `scitex_sdk.app.embed`
  exports `normalize_opens` and `Opens` (`opens_project(root)`,
  `opens_file(name)`), so every host decides menu membership the same way.

## [0.5.4] - 2026-12-03

- The client sends an API token only over `https://`, or over `http://` to
  loopback. `PlatformClient`, `dev_install` and `publish` refuse any other
  `http://` target before the request (`InsecureTransportError`); a private
  network without TLS opts in with `SCITEX_ALLOW_INSECURE_HTTP=1`. The refusal
  names the host, never the token.
- `TierRateLimiter` without explicit `buckets` reads `SCITEX_API_RATE_BUCKETS`
  on every check, so a host that builds the limiter once still sees settings
  changes. Explicit constructor buckets still win.

## [0.5.3] - 2026-11-29

- API-V003 is judged only by the package that owns the plugin. The contract test
  applies the cwd project's `verb_exceptions:` only to a plugin that project
  declares under `scitex.apis` (`api_verbs.dictionary_for`); for any other
  installed plugin (a host checking its admitted leaves, `api list` over
  installed packages) V003 is skipped, because the leaf's dictionary is not in
  its wheel and its own CI enforces it. Explicit `verb_exceptions=` and the
  `PS-SDK-API` audit (repo dictionary) are unchanged.

## [0.5.2] - 2026-11-29

- `ApiOperation(secret_fields=(...))` / `ApiRoute.secret_fields`: fields of
  the answer's `data` that carry a one-time secret (a minted API key). The SDK
  never keeps them in a stored idempotent replay, on REST or hosted MCP: a
  replay answers `<field>: null` and `<field>_redacted: true` (API-I001).
  Declared in the descriptor and in OpenAPI as `x-scitex-secret-fields`.
  `api_ops.redact_secrets(op, body)` is the one implementation; a host no
  longer needs its own idempotency store subclass to keep secrets out of
  replays.
- Compatibility: additive. `routes[].secret_fields` is written to the inert
  descriptor only when non-empty, so a plugin that declares no secrets writes
  a descriptor byte-identical to 0.5.0's, which every 0.5.x SDK reads. Only a
  plugin that declares secret fields (the Hub's token routes) needs a reader
  on 0.5.2 or later.

## [0.5.1] - 2026-11-29

- An anonymous caller refused by the public tier gets a message it can act on:
  REST 401 `api.unauthenticated`, `api.key_required` and hosted-MCP 403
  `api.tier_required` now say to create an API key, where (the host's
  `SCITEX_API_KEYS_URL`, also returned as `link`), and how to send it
  (`Authorization: Bearer <key>`, an HTTP header for MCP clients). Codes and
  statuses are unchanged.

## [0.5.0] - 2026-11-29

- `scitex_sdk.app.api_plugin` is now a package of cohesive modules
  (`_base`, `_validators`, `_descriptors`, `_route`, `_plugin`, `_openapi`,
  `_discovery`); every public name is re-exported, so imports are unchanged.
- API-D003: `ApiPlugin.contract` stores the declared contract major, so the
  installed inert descriptor (`scitex_api.json`) carries it. A host re-checks
  it at load time (`api_rules.check_contract`, called by
  `api_serve.admitted_plugins`) and refuses an unsupported major into
  `REFUSED` with the rule id. A descriptor without the field reads as
  contract 1. The contract test reports it too.
- API-O001: OpenAPI `operationId` is `<package>.<resource>.<verb>` for every
  operation-grammar route (`ApiRoute.operation_id`, set by
  `ApiOperation.route()`); hand-written routes keep the injective
  `<id>.<method>.<path>` id. A stored id naming another package, covering two
  methods, or disagreeing with the derived operation is refused.
- API-V003: action verbs come from the canonical verb catalogue
  (`scitex_sdk.app.api_verbs`); synonyms (`verify`, `check`, `search`, ...)
  are refused with the canonical verb, and any other verb needs a
  `verb_exceptions:` entry with an inline `# why` in the package's
  `.scitex/dev/cli-audit-dict.yaml` (the key the scitex-dev CLI audit reads).
  Reported by the contract test, the `PS-SDK-API` audit and `api list`.
- `api_urlpatterns` registers literal paths before templated ones, so a
  collection action declared after the resource's `get` (`projects/validate`
  vs `projects/{project_id}`) is reachable instead of answering 405.
- API-V001: a `create` whose result has an `id` answers 201 with
  `Location: /api/v1/<package>/<resource>/<id>`.
- Compatibility: descriptors written by this version carry two new keys
  (`contract`, `routes[].operation_id`), which an SDK older than 0.5.0 refuses
  as unknown fields. Hosts that read leaf descriptors upgrade first.

Public light compute tier (API contract v1 §12, workstream W4).

- `ApiOperation(exposure=...)` and `AuthScope.exposure`: the public-tier
  ceiling `public_eligible | member | privileged` (API-K001). The default is
  `member`; `public=True` implies `public_eligible`; a project-scoped
  operation can never be `public_eligible`. Carried in the inert descriptor
  and in OpenAPI as `x-scitex-exposure`.
- `scitex_sdk.app.api_tier`: the host side of the tier.
  - `SCITEX_API_PUBLIC_TIER` (API-K008) enables `public_eligible` operations
    for anonymous callers (or for any key, `requires: "key"`) under a limits
    profile (`light`, `stats-inline`, `stats-bootstrap`, `figure-inline`,
    `pdf-compile-public`). Configuration can narrow, never widen past the
    ceiling.
  - Priority classes `paid > member > public` from `ApiCaller.tier`
    (API-Q001); every response carries `SciTeX-Priority-Class` (API-Q002).
  - Concurrency slots per pool with a reserved paid share (>= 60 %) and a
    capped public share (<= 20 %); a full pool is 503
    `api.capacity_deferred` with `Retry-After` (API-Q003).
  - `TierRateLimiter`: per-class per-minute and per-day buckets keyed by
    token, or by client IP (IPv6 /64) for anonymous callers (API-H002).
  - Per-call measurement: wall time, thread CPU time, sampled peak memory,
    exact `storage_write` flag; `cost_class_exceeded` in the meter event
    (API-K002/K003). The meter event also carries `priority_class`,
    `sponsored`, `payer`, `usage_kind` (`public_compute`), `limits_profile`
    and `user_id`.
  - `SCITEX_API_ADMISSION.admit(decision, op, caller, request)`: the host's
    credit gate and promotion-budget check before the handler runs; it may
    refuse, or degrade the priority class.
  - A public-class request above its profile's input cap is 413
    `api.request_too_large`; a tier operation that needs a key answers 401
    `api.key_required` to anonymous callers.
- Hosted MCP applies the same public tier as REST: an anonymous session
  lists and calls exactly the operations the tier opens to anonymous
  callers (per-operation anonymous caller keyed by client IP), any key may
  call a tier operation whatever its account tier, every call runs through
  `run_tiered` (admission, limits, slots, measurement), and `_meta.priority_class`
  and the meter event carry the tier fields and `user_id`.
- `ApiCaller.tier`; `ApiCall.tier`, `.priority_class` and `.limits` (the
  public profile a handler must enforce).
- `scitex_sdk.testing.api_examples.assert_examples_within_limits` (API-K004).
- Host hooks given as a dotted path or a class are built once per setting
  value, not per request, so a dotted `InMemoryIdempotencyStore` keeps its
  keys (replays used to be silently lost).
- The served contract suite runs with no public tier and no admission hook,
  so a leaf whose test settings enable a tier still gets the 401 probes.
- Anonymous callers are keyed by client IP, so idempotency keys of different
  anonymous clients never collide.

## [0.4.2] - 2026-11-29

- Add HOSTED MCP (`scitex_sdk.app.api_mcp_http`, API contract v1 §11): the
  declared operations of the admitted plugins served over MCP Streamable
  HTTP, for agents that know a URL and a key. It is stateless, answers JSON,
  handles `initialize`, `ping`, `tools/list` and `tools/call`, and accepts
  protocol revisions 2025-11-25, 2025-06-18 and 2025-03-26.
  - Every `tools/call` runs `api_exec.execute`, the REST core. A success
    carries the REST body as `structuredContent` and `_meta.request_id`. A
    failure is an `isError` result whose `structuredContent` is the full
    problem object (API-M003/M004).
  - `tools/list` is filtered by the caller's scopes and tier (`public` <
    `member` < `paid`, new `ApiCaller.tier`). A host may raise a tool's tier
    but not lower it (API-M002).
  - Authentication goes through a pluggable authenticator with the
    `SCITEX_API_CALLER` contract. Only Bearer is accepted. A missing or
    invalid bearer gets a 401 with `WWW-Authenticate` (optionally naming the
    RFC 9728 resource metadata). Other checks: `Origin` (403), method (405)
    and `MCP-Protocol-Version` (400).
  - Django: `mcp_urlpattern()` mounts `api/v1/mcp` with the REST hooks.
    `protected_resource_metadata()` builds the RFC 9728 document.
- MCP tools derived from operations now carry `outputSchema` (the REST
  envelope around the declared response), `title` and behaviour
  `annotations`.

## [0.4.1] - 2026-11-28

- Add the API INVENTORY (`scitex_sdk.app.api_inventory`): one deterministic
  listing of every API endpoint and MCP tool, tagged with the API contract v1
  rule ids it violates (`docs/design/api-contract-v1/01-rules.md`): D001
  not generated from an operation, D005 dynamic dispatcher, R001-R004 URL
  grammar / casing / plural / trailing slash, V002 verb in path, A001 no
  Bearer credential, A004 anonymous write, E001 not problem+json, E003 HTML
  or login redirect on an API path, T001-T003 tool name / REST<->MCP 1:1 /
  re-namespaced tool, plus the inventory-only X001 (hub view calls leaf
  logic).
  - Per package: `api_click_group(package=...)` gives any leaf CLI
    `<pkg> api list [--format json|csv|md] [--strict]`: its declared
    `scitex.apis` operations (checked with `scitex_sdk.testing.api_contract.check_plugin`,
    the same static rules as the contract test) plus its FastMCP tools.
  - Global: `aggregate()` composes the per-package listings with a host's
    Django URLconf (every pattern via `get_resolver()`: methods, credential
    modes, permission, CSRF exemption, owner hub/leaf, leaf modules a hub view
    calls), ASGI mounts (`/mcp`, websockets), the hosted MCP aggregate
    (namespace and owner per tool) and an optional GET-only live probe. Front
    end: `scitex-sdk api inventory [--django-settings ... --asgi ...
    --hosted-mcp ... --probe-base ...] --output-dir DIR` writes
    `inventory.json`, `inventory.csv` and `index.md`.
- `scitex-sdk api list` lists the SDK's own declaration (`sdk.skills.list`).
- Contract findings for declared operations come from
  `scitex_sdk.testing.api_contract.declaration_violations` (the static subset
  of the contract test and the Dev `PS-SDK-API` audit), so a hand-written
  plugin is reported as API-D001 exactly as the contract test reports it.

## [0.4.0] - 2026-11-28

API contract v1 enforcement (docs/design/api-contract-v1/, workstream W1).

- **Rule ids on every declaration-time refusal.** `scitex_sdk.app.api_rules`
  registers the contract rules; the operation layer raises
  `ApiContractViolation` (an `ApiPluginContractError`) with `.rule`, and the
  message starts with the id: `[API-R003] clew.data.list: resource 'data' must
  be a plural noun`. New declaration checks: reserved package names
  (API-R006), snake_case fields and enum values (API-F001), `<package>.<snake>`
  error codes (API-E002), page limits ≤ 200 and every `list` paginated
  (API-G001), a Job schema with `id` and `state` (API-J001), closed rate-class
  and compute-cost sets (API-H002, API-K001), `module:function` handlers
  (API-D006), contract major (`build_plugin(..., contract="1")`, API-D003),
  duplicate tool names (API-T001).
- **Breaking:** `compute_cost` must be `light|standard|heavy` and `rate_class`
  `anonymous|standard|search|bulk|interactive` for operation-built plugins; a
  `list` operation must be paginated.
- **Public operations** (API-A004): `ApiOperation(public=True)` for a
  side-effect-free read that is not project-scoped. Served without a
  credential; a presented-but-invalid bearer is still 401.
- **Contract test** `scitex_sdk.testing.api_contract`: `assert_contract(PLUGIN)`
  runs the static rules, MCP 1:1 (API-T002), OpenAPI validity (API-O002), and
  probes every operation over the real SDK serving path (401/403/405/400
  problem+json, `X-Request-Id`); `compare(previous, current)` enforces
  additive-only change (API-C001).
- **Dev audit rule `PS-SDK-API`**: the same static rules over source
  declarations (no consumer import); a hand-written plugin reports API-D001.
- **Legacy-route deprecation headers** (API-H003):
  `scitex_sdk.app.api_deprecation.LegacyApiDeprecationMiddleware` adds
  `Deprecation` (RFC 9745), `Sunset` (RFC 8594, beta launch + N months; omitted
  while `SCITEX_API_BETA_LAUNCH_DATE` is unset) and `Link` headers.
- A trailing-slash `/api/v1/` path answers a 404 problem naming the canonical
  path (API-R004); refusals of off-grammar plugins log at ERROR.
- The SDK's own API is now an operation plugin: entry point `sdk`,
  `GET /api/v1/sdk/skills` (public, paginated, MCP `sdk_skills_list`). It was
  previously a hand-written route that the generic host mount refused.

## [0.3.26] - 2026-11-27

- Add the host STORAGE GATE capability: `scitex_sdk.host.storage_budget(request,
  project)` reads the host's storage/spend report (`StorageBudget`: used, quota,
  per-file limit, spend level/percent, link) and
  `require_storage_write(request, project, incoming_sizes=...)` asks the host to
  admit a write before it happens, raising `StorageRefused` (402 spend controls /
  413 quota, with the host's `code` and `link`). Hosts implement it through the
  `SCITEX_STORAGE_GATE` setting (`budget(project_id, request)`,
  `require_storage_write(project_id, request, *, incoming_sizes)`). A host without
  a gate answers `CapabilityUnavailable`, so a leaf refuses to write rather than
  assume it may. Read-only project access is refused (403) before the gate.

- Add the API OPERATION layer (`scitex_sdk.app.api_ops`): a leaf declares
  `ApiOperation(package, resource, verb, handler, ...)` and the SDK derives the
  normalised URL `/api/v1/<package>/<resource>[/{<resource>_id}][/<action>]`,
  the scope `<package>:<resource>:<read|write>`, the MCP tool name
  `<package>_<resource>_<verb>`, status codes (201 create, 202 job, 204
  delete), cursor pagination and the project parameter (`owner/slug`), as
  ordinary `ApiRoute`s of an `ApiPlugin`. `ApiRoute` gains an optional
  `summary`.
- Add generic serving (`scitex_sdk.app.api_serve`): one `api_urlpatterns()`
  line mounts every admitted `scitex.apis` plugin at `api/v1/<id>/` in any
  Django host, with no plugin-specific host code. Auth, scopes, rate limits,
  metering and idempotency storage are host hooks (`SCITEX_API_CALLER`,
  `SCITEX_API_RATE_LIMITER`, `SCITEX_API_METER`,
  `SCITEX_API_IDEMPOTENCY_STORE`, `SCITEX_API_TRUSTED_DISTRIBUTIONS`). Errors
  are RFC 9457 problem+json (never HTML or a login redirect); write operations
  require `Idempotency-Key` and replay; session writes pass CSRF. A plugin off
  the operation grammar is refused, not mounted.
- Add the transport-neutral executor (`scitex_sdk.app.api_exec`) and MCP
  generation (`scitex_sdk.app.api_mcp`): every operation is one FastMCP tool
  whose input schema is the REST request schema, run through the same
  executor, so REST and MCP map 1:1.

## [0.3.25] - 2026-11-20

- Render project pickers and provider metadata in explicitly configured standalone
  mode without requiring a login session. Hosted anonymous renders still hide
  these controls; provider, project and storage authorization are unchanged.
- Honor the explicitly registered host API authenticator when authorizing a
  project capability. Bind its confirmed identity to the current request before
  project/storage resolution; preserve session precedence, standalone behavior,
  inaccessible-project refusal and write checks. Credential validation and key
  permissions remain the host's responsibility.

- Declare the UI linter provider replacement for the installed scitex-ui
  release's complete advertised rule set (UI101-105 up to 0.12.1, UI101-106
  in 0.13.0, UI101-107 from 0.14.0). A stale scitex-ui next to the SDK no
  longer makes scitex-dev refuse to run any linter; the SDK still never
  requires the retired distribution.

- Use the Node 24 Python setup action and verify its selected executable before
  creating each CI/release environment. Preserve source, wheel, frontend and
  strict access gates across Python 3.11–3.13.

## [0.3.24] - 2026-11-12

- Require Config 0.3.8 or newer so minimum-dependency installations on Python
  3.10 use its supported PyYAML dependency range.
- Read Django-rendered CSRF tokens before falling back to the CSRF cookie, so
  project and scope changes work with HttpOnly cookies. Export the shared
  frontend helper and update both shipped picker bundles.
- Route CPU validation and release jobs through shared organization admission
  and the quarantine-aware runner pool. Preserve fork refusals, test coverage,
  dependency checks and publication ordering.
- Clarify test contracts without changing their refusal conditions; add real
  HTTP controls for CSRF headers and workflow routing regression checks.

## [0.3.23] - 2026-11-04

- Declare the existing canonical SDK CLI through the installed `scitex.cli`
  provider metadata (`sdk = "scitex_sdk.cli:main"`). Keep the existing
  `scitex-sdk` launcher, Python API, App/UI assets, and dependency graph.
- Document declaration discovery and independent operator exposure settings;
  publication supplies capability metadata and does not force a client to load it.

## [0.3.22] - 2026-11-04

- Add opt-in uniform content-tab widths through the shared tab primitive and
  `--stx-content-tabs-tab-width`. Preserve default sizing and semantic selection
  colors; long labels wrap and overflowing rows scroll horizontally.
- Verify the public CSS entry point, custom widths, minimum hit areas and
  unchanged defaults in desktop/mobile light/dark browser checks.

## [0.3.21] - 2026-11-04

- Recognize generated CSS from nested Vite projects through their enumerated
  package build command, static output directory, manifest and authored inputs.
  Keep ambiguous or unsupported builds subject to ordinary inspection, and
  continue checking authored header and shell styles.

## [0.3.20] - 2026-11-04

- Build source-proven Web API descriptors into wheel dist-info through a shared backend-neutral producer and Hatch adapter; reject competing metadata producers without importing consumers.

- Preserve documentation ownership across host module replacement: prefer the
  closest explicit pane (including empty suppression), prune detached header
  instances and adopt only an unambiguous picker in an explicit owning region.

- Add an optional host-supplied API documentation action to the canonical
  TypeScript/React header, preserving project-picker state and refusing unsafe
  URLs. The SDK supplies no host route or domain capability catalog.

- Recheck declared Web APIs after staged or unstaged handler/descriptor deletions,
  while preserving the chrome hooks' changed-file policy. Document the five
  discovery paths and distinguish source contracts, installed providers and
  host admission.

- Resolve the public standalone-host helper lazily so descriptor imports do not initialize standalone logging or user directories; preserve function identity and discovery.

- Declare an opt-in read-only Web `skills` route over actual bundled SDK/App/UI skill IDs, with a pure Python resource reader and no host/user discovery.

- Add SDK-owned `PS-SDK-WEB` source descriptor/handler checks through the existing Dev project-audit and native-hook providers, without importing or enabling consumer APIs.
- Appmaker CSS validator gains tier 2d: margin/padding set on the app
  container itself (`#main-content`, `#app-mount`, `.ws-module-pane`) is
  reported, since it shrinks the largest app content. Zero resets stay
  silent, as do margins on the app's own children; bare `var()`/`env()`
  values are a declared blind spot. Calibrated silent over FigRecipe,
  Writer, Stats, and SDK CSS (123 files).
## [0.3.19] - 2026-11-03

- Recognize Vite builds through their real, owned manifest source inputs,
  including host `apps/**/static/**/ts` layouts. Generated bundles containing
  shared SDK header styles defer to authored source inspection.
- Keep unbound manifests, ignored or symlinked inputs, escaping/unlisted outputs
  and authored header overrides subject to the existing ownership checks.

## [0.3.18] - 2026-11-02

- Bound phone content-only shells to remaining viewport flex space below the
  natural host header when AI, Files and Viewer are explicitly unused; keep
  used utility stacks reachable by page scrolling.
- Restrict mobile sizing, gestures and collapse preferences to shell-owned
  utility sidebars. Nested app Details panes keep their state, dimensions and
  ARIA ownership across breakpoints and gestures.
- Content-fingerprint the two changed shell stylesheets and mobile runtime.
  Add real Chromium frame/scroll/ownership regressions to the existing automatic
  frontend gate, plus rendered-template hash checks.
- Preserve the seven unrelated source/bundle drifts and existing strict audit
  debt as separate work; this narrow release rebuilds only mobile-swipe.
- Public availability requires the normal release workflow and independently
  verified PyPI artifacts. Feature and metadata CI alone are not evidence of
  publication.

## [0.3.17] - 2026-11-01

- Expose request-local project view selections independently of remembered
  preference; authorize project access with optional `remember=False`.
- Expose public PDF page surfaces and viewport coordinate conversion, with
  opt-in selectable text and link layers. Existing two-argument render
  callbacks remain supported.
- Add the shared DataTable, focus-aware filter fields, and source ownership
  checks. Their public UI builds ship in the Python wheel.
- Published to PyPI on 2026-11-01 UTC. LivePaper 0.2.20 and Writer consumers
  use the released SDK APIs; source installation alone is not publication
  evidence.

- Normalize AppHeader and ProjectSelector typography independently of page root
  fonts, and limit Creator button styles to its action rows. Add Chromium
  regressions for both themes, phone/desktop layouts and scope availability.

- Add opt-in main-details panes layout with a shared 320px Details default,
  responsive bounds and phone width, and collapse behavior preserving host
  restored inline sizes. See docs/ui/main-details-panes.md; this opt-in mode remains experimental.

- Creator starter choices and primary buttons use the semantic navy/gold primary-action roles; the
  in-app header reads SciTeX SDK while launcher labels remain SDK.

- AppHeader auto-mount immediately places an existing direct SDK project picker
  in its canonical slot, preserving the control and avoiding a second header row
  while leaf viewer modules load.

## [0.3.16] - 2026-10-31

Picker disabled-with-reason contract (PR #90): `ProjectEntry` gains
`disabled`/`disabled_reason` (absent by default, legacy-safe); the scoped
listing advertises `user_scope_disabled_reason` so a host can grey out All
Projects instead of hiding it, and both views refuse disabled ids and
disabled user-scope with 403 on a single provider read. TS renders disabled
rows greyed (`aria-disabled` + tooltip) and refuses them on
command/click/keyboard; non-string reason fails closed.

## [0.3.15] - 2026-10-24

UA-native controls follow the app theme (PR #87, operator 2026-10-24):
light/dark palettes declare `color-scheme` so select popups, checkboxes,
radios, and scrollbars render in the app theme instead of the OS default
(bright dropdown in dark mode). 2 new branding tests.

## [0.3.14] - 2026-10-23

Shared scrollbar surface + shell-head wiring (operator 2026-10-23):
`shell/scrollbars.css` paints the default scrollbar for every scroll
container from workspace tokens (thumb/border-default, track/bg-secondary,
hover/border-hover), `color-scheme: light/dark` per theme, wired into
shell.css/all.css bundles AND loaded in `standalone_shell.html` right
after theme.css (leaf pages include shell files individually, never the
bundles — bundle-only wiring reached zero pages). New linter STX-UI115
(warning) flags leaf-local scrollbar colouring; STX-UI116 covers
short tab titles.

## [0.3.13] - 2026-10-23

Tab chrome SSOT, short titles + official mark (operator 2026-10-23):
`shell_title` strips a `SciTeX ` prefix (tab carries no brand text —
the favicon IS the brand; project name lives in the app page), new
linter STX-UI116 (warning) flags hardcoded `SciTeX `-prefixed
`data-app-title` / `<title>` in templates, and the canonical favicon is
the official white-on-navy mark (same snake geometry, no dev-vs-prod
conditional; PNG set regenerated).
- Leaf-declared launcher `group` (operator 2026-10-23): optional manifest
  field `foundation` | `work` | `publication` (closed enum, typo is a
  validator ERROR; omitted = host keeps existing grouping), readable at
  runtime via `ScitexAppConfig.app_group`. Tile labels go short
  (`Cards`, `Agent Container`, `Storage`, `Scholar`, `Stats`, `FigRecipe`,
  `Writer`): the `SciTeX ` prefix is now a validator ADVISORY, and tile
  label vs in-app header title are independent strings. Leaf value edits +
  hub launcher dedup (agent-container WORK duplicate dropped) are App-lane
  execution.

## [0.3.12] - 2026-10-22

Identical-row pack (PR #73): STX-UI112 hardcoded tab titles, UI-113
AppHeader selector overrides, UI-114 parallel button bases; scoping
fixes (Django comments, block comments, vendor/_sphinx/test dirs, hub
_native hatch, directional-only UI-111). SDK inspector skips the global
header subtree (PR #69). Layout doctrine: main content vs Details pane.

## [0.3.11] - 2026-10-22

Project picker on the SDK App (PR #66): Writer-shaped project-scoped
picker in the AppHeader slot, "not selected" default, resume-on-change
prefills the scaffold target. Drift enforcement pack (PR #70):
STX-UI108..113 — leaf-local header, hub duplicate manifests (label/icon
only), hardcoded launcher icons (hub_native hatch for chat/settings),
directional !important (display toggles out of scope), hardcoded tab
titles, AppHeader selector overrides; vendor/_sphinx trees unscanned;
doctrine + 135 linter tests.

## [0.3.10] - 2026-10-20

Naming contract draft + SDK App GUI parity (PR #59): `APP_NAMING_CONTRACT.md`
(slug is mount leaf, label family form advisory, AppConfig namespaced),
validator slug-format error + label advisory, wizard mounts shared AppHeader.
Operator label decisions (PR #61): SDK tile `SDK`, renames recorded for
Storage/Scholar/Stats. Leaf icon ownership (PR #63): SDK tile
`fa-wand-magic-sparkles`, contract rule 6, wizard full-pane width.
Favicon SSOT (PR #64): canonical SVG + PNG set (16/32/180/192/512),
branding partial emits SVG + PNG alternate + apple-touch-icon, validator
favicon-drift advisory.

## [0.3.9] - 2026-10-20

Underline-only selected tab in theme `--accent` (PR #60): selected tab
is now underline-only (SciTeX navy in light theme, gold in dark) with
no box, no surface tint, and no weight change. Applied to
`content-tabs.css` and `panes.css` together so the selected look does
not fork by viewport. Contract tests repinned; a11y half
(`aria-selected`, roving tabindex, outside focus ring) unchanged.

## [0.3.8] - 2026-10-19

SciTeX SDK App as canonical custom-app creation (PR #57): creator
product renamed (manifest label, AppConfig verbose_name, CLI/skill copy;
slug, URLs, DB label unchanged); scaffolds emit `mount_policy
login_required` by default; shared `.stx-layout-fill` utility; stale
hub-mount claims fixed. Plus appmaker shared SSoT header row in the
create-app scaffold (PR #54) and `--bg-primary` theme alias for both
shell themes (PR #55).

## [0.3.7] - 2026-10-19

Standardized selected-tab state in the shared Tabs primitive (PR #53):
selected = subtle surface + brand-blue text + semibold + 2px underline
indicator read from `aria-selected`; new `css/app/content-tabs.css`
shared primitive with `panes.css` phone tab bar aligned to the same tokens.

## [0.3.6] - 2026-10-15

Declared UI provider transition (PR #38): canonical SDK replacement of the
legacy UI linter provider, the compatible Dev provider SPI required in every
SDK tooling extra, and import-boundary tests isolated from adjacent installed
providers.

## [0.3.5] - 2026-10-12

Identity re-export of `ScitexAppConfig` at the `scitex_sdk.app` root
(lazy, Django-free plain import preserved; PR #50) — the public
migration target for consumers subclassing the leaf AppConfig.

## [0.3.4] - 2026-10-09

Fail-closed MCP backend selection on file tools, default local (PR #43);
SDK UI ships under the `scitex_sdk_ui` label, migration-free, resolving
the retired scitex_ui label collision (PR #44).

## [0.3.3] - 2026-10-09

Leaf API endpoint successors (PRs #39/#40/#41, re-plan of closed #33/#34/#36):
opt-in leaf API admission with deny-before-import (#39); shared project
picker commands and configurable shortcuts (#40); agent envelope,
request-bound scope, companion expansion, canonical chat registration (#41).
App contract takes the namespaced `scitex_sdk_app` label coexisting with
the persisted `scitex_app` chat identity (lead call option (a)).

## [0.3.2] — 2026-10-03

### Fixed
- FileSystemBackend containment is component-based: sibling-prefix escapes
  (`../project-other/`) are refused on read/write/list/delete/rename/copy,
  and the tree-listing fallback validates through the same containment while
  iterating the validated target with logical alias-namespace metadata.
- `get_files(backend="local"/"filesystem")` selects the filesystem backend
  explicitly, even under ambient `SCITEX_API_TOKEN`; custom registration
  still wins and cloud auto-selection is unchanged.
- `project_access(write=True)` refuses a non-explicit-True grant before
  project-path resolution and revalidates after; missing/raising permission
  checks map to `CapabilityUnavailable`.

### Added
- Optional tagged project-scope capability: `ProjectSelection`,
  `ScopedProjectProvider`, `supports_scoped_capability`, and
  `scoped_project_listing_view` (allow_user_scope advertisement, tagged
  commit via one `remember_scope`, legacy paths byte-compatible).
- Narrow generic `plugins.leaf_declarations` accessor for Hub consumers
  (caller-named attributes, absence tolerated, `LeafContractError` on
  invalid values).

## [0.3.1] — 2026-10-03

### Fixed
- Serve packaged static assets from the standalone Django development server
  when DEBUG is false, using the existing `--insecure` runserver option.
- Allow read-only template context resolution with explicit `remember=False`.
  Omitted arguments retain the existing project-selection persistence behavior.
- Preserve the selected user/application scope and wait for successful project
  persistence before updating the active project.
- Avoid duplicate shared project-picker catalogs while retaining translations.

## [0.3.0]

### Changed

- Move App and UI implementations, templates, assets, translations and skills
  into `scitex_sdk.app` and `scitex_sdk.ui`; the SDK no longer imports or
  requires the retired App/UI distributions.
- Version both components with the SDK distribution. Preserve existing Django
  database labels, chat migration identity, template blocks and environment
  settings while migrating Python and template/static resource paths.
- Ship the frontend as `@scitex/sdk` inside the Python package, with concrete
  component exports and a shared package directory lookup.
- Provide `scitex-sdk app` and `scitex-sdk ui` CLI groups alongside the creator
  wizard and GUI lifecycle. Generated apps use SDK contracts and shell
  templates in both standalone and plugin modes.
- Verify source/sdist/wheel package bytes, frontend exports and version identity
  before publishing. Run full source and installed-wheel suites, strict access
  controls and the frontend checks on pull requests and release branches.
- Normalize optional host project aliases only to IDs in the request's
  accessible project list, before consulting storage or remembering a selection.

### Fixed

- Reject missing, empty, non-string and malformed project-selection POST input
  before creating or consulting a provider. Invalid submissions cannot fall
  back to a stored project. Ordinary navigation without an explicit selection
  retains its authorized stored-project fallback.
- Extract the matching version's changelog entry for GitHub release notes.

### Release gates

- The `project` and `all` extras require a genuine public scitex-dev>=0.62.0
  release. Publication also requires a normal built-wheel `[all]` installation,
  `pip check` and direct SDK ownership inspection.
- Sequential SDK publication reports any transitive predecessor packages as
  `DEPENDENCY_RETIREMENT_NOT_READY`. The separate strict retirement workflow
  still requires genuine canonical consumer releases and clean public graphs;
  SDK publication and the public App/UI repository archives do not certify
  completed consumer migration or deployment.

## [0.1.0] — 2026-09-14

### Added
- `scitex_sdk.app` — facade re-exporting `scitex_app`'s documented public
  surface (18 names) **by identity** (`scitex_sdk.app.X is scitex_app.X`).
- `scitex_sdk.ui` — facade re-exporting `scitex_ui`'s documented public
  surface (5 names) by identity.
- `tests/test_facade_identity.py` — asserts every re-export is the identical
  object as the original (the bar that makes the consumer import rewrite
  mechanical + behavior-neutral).

### Notes
- The facade `depends on` `scitex-app>=0.24.0` + `scitex-ui>=0.20.3` (the
  published floors); it does not vendor them yet.
- No consumer-visible behavior change: `scitex-sdk` is additive. The original
  `scitex-app` / `scitex-ui` distributions are untouched at this step; they
  become thin compat shims only in a later step.
- Facade-first decision + the app/ui boundary-kept-inside-the-SDK rule: ADR
  0001 (scitex-app), ADR 0003 (scitex-ui).
