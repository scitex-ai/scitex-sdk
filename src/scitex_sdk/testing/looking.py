"""Somebody who may only look changes nothing: every address of an app is tried.

A promise about "every address" is kept only by a test that finds the addresses
itself, so they are read from the app's ``urlpatterns``::

    from scitex_sdk.testing.looking import assert_looking_changes_nothing
    from my_app._django.urls import urlpatterns

    def test_looking_changes_nothing(viewer, project, model):
        assert_looking_changes_nothing(
            urlpatterns,
            prefix="/apps/my-app/",
            client=viewer,                      # signed in, may only look
            folder=project,
            values={"name": ["intro.tex"], "pk": 1},
            effects=["api/save/<str:name>", "api/ask/"],
            unchanged={"calls of the AI model": lambda: len(model.calls)},
        )

It fails when

* an address has a parameter that ``values`` does not name (a new address is
  never left out silently), or cannot be reached below ``prefix``;
* the folder differs, byte by byte, after a request, whatever was answered: a
  page can change something and still show an error;
* something in ``unchanged`` differs after a request. An effect need not be in
  the folder: a call of an AI model costs money, a row lies in a database;
* an address named in ``effects`` does not refuse. Its answer must be exactly
  one of ``refused``: a 400 says that the input was looked at before the right,
  so with better input the action might have run.

What it cannot see: something that a background job does after the answer, and
whether a 404 comes from the missing right or from a value that does not exist.
Use values that exist, or ask for ``refused=(403,)``. An endless stream has to
end by itself in the test.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union
from urllib.parse import quote

from ._folder import differences, state_of

METHODS = ("GET", "POST", "PUT", "DELETE")


@dataclass(frozen=True)
class Address:
    """One address of the app: its route as written, its name, its parameters."""

    route: str
    name: str
    #: ``(text with %(parameter)s, parameters)``: one per form of a regular expression.
    forms: tuple
    converters: Mapping[str, Any]


@dataclass(frozen=True)
class Visit:
    """One request and its answer (``status`` is ``None`` when the view raised)."""

    method: str
    url: str
    route: str
    status: int | None


def addresses(urlpatterns: Sequence, *, _above: tuple = ("", "", (("", ()),), {})):
    """Every :class:`Address` in ``urlpatterns``, those of ``include()`` too."""
    from django.urls import URLResolver
    from django.utils.regex_helper import normalize

    route, space, forms, converters = _above
    found = []
    for entry in urlpatterns:
        part = str(entry.pattern)
        # As Django joins them for ``resolver_match.route``.
        joined = route + (part.removeprefix("^") if route else part)
        here = tuple(
            (text + more, (*names, *others))
            for text, names in forms
            for more, others in normalize(entry.pattern.regex.pattern)
        )
        known = {**converters, **entry.pattern.converters}
        if isinstance(entry, URLResolver):
            below = f"{space}{entry.namespace}:" if entry.namespace else space
            found += addresses(entry.url_patterns, _above=(joined, below, here, known))
        else:
            name = f"{space}{entry.name}" if entry.name else ""
            found.append(Address(joined, name, here, known))
    return found


def _urls(address: Address, values: Mapping[str, Any], prefix: str) -> Iterator[str]:
    """The address with every combination of the values its parameters can have."""
    seen = set()
    for text, names in address.forms:
        choices = []
        for name in names:
            given = values[name]
            several = isinstance(given, (list, tuple))
            choices.append(given if several else [given])
        for chosen in itertools.product(*choices):
            filled = {
                name: address.converters[name].to_url(value)
                if name in address.converters
                else str(value)
                for name, value in zip(names, chosen)
            }
            url = prefix + quote(text % filled, safe="/~:@!$&'()*+,;=")
            if url not in seen:
                seen.add(url)
                yield url


def _reached(response, address: Address) -> bool:
    """Whether the request got to this address and not to another one."""
    from django.urls import Resolver404

    try:
        return response.resolver_match.route.endswith(address.route.removeprefix("^"))
    except Resolver404:
        return False


def _ask(client, method: str, url: str, body):
    """The answer, read to its end: a stream does its work while it is read."""
    if method == "GET":
        response = client.get(url)
    else:
        data, kind = (
            body if isinstance(body, tuple) else (json.dumps(body), "application/json")
        )
        response = client.generic(method, url, data, content_type=kind)
    if getattr(response, "streaming", False):
        for _ in response:
            pass
    return response


def assert_looking_changes_nothing(
    urlpatterns: Sequence,
    *,
    client,
    folder: str | Path,
    values: Mapping[str, Any],
    effects: Collection[str],
    refused: Collection[int] = (403, 404),
    prefix: str = "/",
    bodies: Mapping[str, Any] = {},
    unchanged: Mapping[str, Callable[[], Any]] = {},
) -> list[Visit]:
    """Visit every address with GET, POST, PUT and DELETE; fail with every finding.

    Args:
        client: a ``django.test.Client`` of somebody who may only look.
        folder: the project folder that must stay as it is.
        values: for each parameter name a value, or a list of values to try.
        effects: the addresses with an effect, each by its route as written in
            the ``urlpatterns`` or by its name (``namespace:name``). POST, PUT
            and DELETE must be refused there; 405 is right for a method the
            address does not have, but at least one method must be refused.
        refused: the statuses that count as a refusal.
        prefix: where the ``urlpatterns`` are mounted in the test's URLconf.
        bodies: for an address (named as in ``effects``) what is sent with POST,
            PUT and DELETE: something to send as JSON, or ``(data, content type)``.
            Elsewhere it is ``{}``.
        unchanged: ``{what: function}``; the answer of each function must stay
            the same.

    Returns:
        Every visit, for further assertions of the app.
    """
    if getattr(getattr(client, "handler", None), "enforce_csrf_checks", False):
        raise ValueError(
            "the client must not enforce CSRF checks: their 403 would hide "
            "whether the app asks for the right to write"
        )
    every = addresses(urlpatterns)
    if not every:
        raise AssertionError("there is no address in these urlpatterns")
    findings: list[str] = []
    known = {a.route for a in every} | {a.name for a in every if a.name}
    for named in sorted({*effects, *bodies} - known):
        findings.append(f"no address is called {named!r}")

    visits: list[Visit] = []
    state = state_of(folder)
    counts = {what: count() for what, count in unchanged.items()}
    for address in every:
        missing = sorted(
            {name for _, names in address.forms for name in names} - set(values)
        )
        if missing:
            findings.append(
                f"{address.route!r}: no value for the parameter {', '.join(missing)}"
            )
            continue
        has_effect = address.route in effects or (
            bool(address.name) and address.name in effects
        )
        body = bodies.get(address.route, bodies.get(address.name, {}))
        for url in _urls(address, values, prefix):
            answers = {}
            for method in METHODS:
                what = f"{method} {url}"
                try:
                    response = _ask(client, method, url, body)
                except Exception as exc:  # noqa: BLE001 - whatever the view raises
                    status = None
                    findings.append(f"{what}: raised {type(exc).__name__}: {exc}")
                else:
                    status = response.status_code
                    if status == 500:
                        findings.append(f"{what}: answered 500")
                    if not _reached(response, address):
                        findings.append(
                            f"{what}: does not reach the address {address.route!r}"
                        )
                visits.append(Visit(method, url, address.route, status))
                answers[method] = status
                now = state_of(folder)
                findings += [f"{what}: {said}" for said in differences(state, now)]
                state = now
                for thing, count in unchanged.items():
                    value = count()
                    if value != counts[thing]:
                        findings.append(
                            f"{what}: {thing}: {counts[thing]!r} became {value!r}"
                        )
                        counts[thing] = value
            if has_effect:
                writes = {m: s for m, s in answers.items() if m != "GET"}
                for method, status in writes.items():
                    if status not in refused and status not in (405, None):
                        findings.append(
                            f"{method} {url}: has an effect and answered {status}, "
                            f"not {' or '.join(map(str, refused))}"
                        )
                if not any(status in refused for status in answers.values()):
                    findings.append(f"{url}: has an effect and no method was refused")
    if visits and not any(v.method == "GET" and v.status == 200 for v in visits):
        findings.append(
            "no page could be opened (no GET answered 200): may this client look?"
        )
    if findings:
        lines = "\n".join(f"  {finding}" for finding in findings)
        raise AssertionError(f"looking is not harmless ({len(findings)}):\n{lines}")
    return visits


__all__ = ["METHODS", "Address", "Visit", "addresses", "assert_looking_changes_nothing"]
