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
            query={"project": "owner/slug"},    # added to every address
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
  so with better input the action might have run;
* every answer to one method is 404: then the ``prefix``, the ``query`` or the
  values are probably wrong, and nothing was tried.

Where one address runs several actions, some of which only read, send each of
them (``bodies``) and say with a function which ones have an effect::

    bodies={"run/": [{"action": "list"}, {"action": "delete"}]},
    effect_of=lambda address, method, parameters: (
        address.route == "run/"
        and method == "POST"
        and parameters.get("action") == "delete"
    ),

What it cannot see: something that a background job does after the answer, and
whether a single 404 comes from the missing right or from a value that does not
exist. Use values that exist, or ask for exactly 403. An endless stream has to
end by itself in the test.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union
from urllib.parse import quote, urlencode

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
    #: What was sent: the query, the fields of a JSON body, the address's parameters.
    parameters: Mapping[str, Any]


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


def _urls(address: Address, values: Mapping[str, Any], prefix: str) -> Iterator[tuple]:
    """``(url, parameters)`` for every combination of the values there are."""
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
                yield url, dict(zip(names, chosen))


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


def _statuses(given) -> tuple:
    return (given,) if isinstance(given, int) else tuple(given)


def _named(table, address: Address, default=None):
    """What ``table`` says about the address, by its route or by its name."""
    if address.route in table:
        return table[address.route]
    return table.get(address.name, default) if address.name else default


def assert_looking_changes_nothing(
    urlpatterns: Sequence,
    *,
    client,
    folder: str | Path,
    values: Mapping[str, Any],
    effects: Collection[str] | Mapping[str, int | Collection[int]] = (),
    effect_of: Callable[[Address, str, dict], Any] | None = None,
    refused: int | Collection[int] = (403, 404),
    prefix: str = "/",
    query: Mapping[str, Any] = {},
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
            address does not have, but at least one method must be refused. As
            a mapping it gives each address its own refusal:
            ``{"api/save/": 403, "api/ask/": (403, 404)}``.
        effect_of: for requests that the address alone does not decide:
            ``effect_of(address, method, parameters)``, with the
            :class:`Address` and :attr:`Visit.parameters`. ``True``: the request
            must be answered with ``refused``. A status or several: with one of
            these. ``False`` or ``None``: this function names no effect.
        refused: the status or statuses that count as a refusal, where
            ``effects`` or ``effect_of`` gives none.
        prefix: where the ``urlpatterns`` are mounted in the test's URLconf.
        query: added to every address, for example ``{"project": "owner/slug"}``.
        bodies: for an address (named as in ``effects``) what is sent with POST,
            PUT and DELETE: something to send as JSON, or ``(data, content type)``.
            A list is several of these, sent one after the other. Elsewhere
            it is ``{}``.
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
    if not isinstance(effects, Mapping):
        effects = dict.fromkeys(effects, refused)
    findings: list[str] = []
    known = {a.route for a in every} | {a.name for a in every if a.name}
    for named in sorted({*effects, *bodies} - known):
        findings.append(f"no address is called {named!r}")

    visits: list[Visit] = []
    state = state_of(folder)
    counts = {what: count() for what, count in unchanged.items()}

    def visit(address, method, url, body, parameters) -> int | None:
        """One request, and what it changed."""
        nonlocal state
        what = f"{method} {url}" + (f" with {body}" if body else "")
        status = None
        try:
            response = _ask(client, method, url, body)
        except Exception as exc:  # noqa: BLE001 - whatever the view raises
            findings.append(f"{what}: raised {type(exc).__name__}: {exc}")
        else:
            status = response.status_code
            if status == 500:
                findings.append(f"{what}: answered 500")
            if not _reached(response, address):
                findings.append(f"{what}: does not reach the address {address.route!r}")
        visits.append(Visit(method, url, address.route, status, parameters))
        now = state_of(folder)
        findings.extend(f"{what}: {said}" for said in differences(state, now))
        state = now
        for thing, count in unchanged.items():
            value = count()
            if value != counts[thing]:
                findings.append(f"{what}: {thing}: {counts[thing]!r} became {value!r}")
                counts[thing] = value
        return status

    def expect(method, url, body, status, right, also=()) -> None:
        if status is not None and status not in (*right, *also):
            sent = f" with {body}" if body else ""
            findings.append(
                f"{method} {url}{sent}: has an effect and answered {status}, "
                f"not {' or '.join(map(str, right))}"
            )

    function_named_one = False
    for address in every:
        missing = sorted(
            {name for _, names in address.forms for name in names} - set(values)
        )
        if missing:
            findings.append(
                f"{address.route!r}: no value for the parameter {', '.join(missing)}"
            )
            continue
        by_address = _named(effects, address)
        given = _named(bodies, address, {})
        several = given if isinstance(given, list) else [given]
        for url, filled in _urls(address, values, prefix):
            if query:
                url = f"{url}?{urlencode(query, doseq=True)}"
            refusals = 0
            for method, body in [
                ("GET", None),
                *((m, body) for m in METHODS[1:] for body in several),
            ]:
                fields = body if isinstance(body, Mapping) else {}
                parameters = {**query, **fields, **filled}
                status = visit(address, method, url, body, parameters)
                by_function = effect_of and effect_of(address, method, parameters)
                if by_function is not None and by_function is not False:
                    function_named_one = True
                    right = refused if by_function is True else by_function
                    expect(method, url, body, status, _statuses(right))
                elif by_address is not None and method != "GET":
                    expect(method, url, body, status, _statuses(by_address), (405,))
                if by_address is not None:
                    refusals += status in _statuses(by_address)
            if by_address is not None and not refusals:
                findings.append(f"{url}: has an effect and no method was refused")
    if effect_of and not function_named_one:
        findings.append("effect_of named no request, so it proves nothing")
    for method in METHODS:
        answers = {v.status for v in visits if v.method == method}
        if answers == {404}:
            findings.append(
                f"every answer to {method} is 404: the prefix, the query or the "
                "values are probably wrong, so nothing was tried"
            )
    if visits and not any(v.method == "GET" and v.status == 200 for v in visits):
        findings.append(
            "no page could be opened (no GET answered 200): may this client look?"
        )
    if findings:
        lines = "\n".join(f"  {finding}" for finding in findings)
        raise AssertionError(f"looking is not harmless ({len(findings)}):\n{lines}")
    return visits


__all__ = ["METHODS", "Address", "Visit", "addresses", "assert_looking_changes_nothing"]
