"""A chat session is its user's own.

A real host process: Django with a database file, sign-in sessions and the CSRF
check, in a process of its own because the suite runs without a database.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[4] / "src"

HOST = """
import json, sys
import django
from django.conf import settings

mode, database = sys.argv[1:]
settings.configure(
    SECRET_KEY="chat-owner-tests",
    ALLOWED_HOSTS=["*"],
    ROOT_URLCONF="scitex_sdk.app._chat._django",
    INSTALLED_APPS=[
        "django.contrib.contenttypes", "django.contrib.auth",
        "django.contrib.sessions", "scitex_sdk.app._chat",
    ],
    MIDDLEWARE=[
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
    ],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": database}},
    USE_TZ=True,
    **({"SCITEX_APP_MODE": mode} if mode else {}),
)
django.setup()
import scitex_sdk.app._chat._django as urls
urls.urlpatterns = urls.chat_urlpatterns

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import Client

URL = "/api/chat/sessions/"
found = {}

# A session from before there were owners, then the migration.
call_command("migrate", "scitex_app", "0001", verbosity=0)
with connection.cursor() as cursor:
    cursor.execute(
        "INSERT INTO scitex_app_chatsession (id, title, created_at, updated_at)"
        " VALUES (77, 'old', '2026-01-01', '2026-01-01')"
    )
call_command("migrate", verbosity=0)
call_command("makemigrations", "scitex_app", check=True, dry_run=True, verbosity=0)

def client(name):
    one = Client(enforce_csrf_checks=False)
    one.force_login(User.objects.create_user(name))
    return one

def titles(one):
    answer = one.get(URL)
    return [row["title"] for row in answer.json().get("sessions", [])] or answer.status_code

def send(one, method, url, data=None, **headers):
    return getattr(one, method)(
        url, json.dumps(data or {}), content_type="application/json", headers=headers
    )

nobody, ann, bob = Client(), client("ann"), client("bob")
found["nobody lists"] = titles(nobody)
found["nobody creates"] = send(nobody, "post", URL, {"title": "n"}).status_code
found["nobody reads the old one"] = nobody.get(f"{URL}77/").status_code

made = send(ann, "post", URL, {"title": "ann's"}).json()["id"]
own, messages = f"{URL}{made}/", f"{URL}{made}/messages/"
said = {"role": "user", "content": "hello"}
found["ann writes"] = send(ann, "post", messages, said).status_code
found["ann lists"] = titles(ann)
found["ann reads the old one"] = ann.get(f"{URL}77/").status_code
found["bob lists"] = titles(bob)
found["bob on ann's"] = [
    bob.get(own).status_code,
    bob.get(messages).status_code,
    send(bob, "patch", own, {"title": "bob's"}).status_code,
    send(bob, "post", messages, said).status_code,
    send(bob, "delete", own).status_code,
]
found["nobody on ann's"] = [nobody.get(own).status_code, send(nobody, "delete", own).status_code]
found["ann's afterwards"] = [
    ann.get(own).json()["title"],
    [row["content"] for row in ann.get(messages).json()["messages"]],
]

strict = Client(enforce_csrf_checks=True)
strict.cookies = ann.cookies
found["no token"] = [
    strict.get(own).status_code,
    send(strict, "post", URL).status_code,
    send(strict, "patch", own, {"title": "x"}).status_code,
    send(strict, "delete", own).status_code,
    send(strict, "post", messages, said).status_code,
]
token = "a" * 32
strict.cookies[settings.CSRF_COOKIE_NAME] = token
found["with token"] = send(strict, "post", URL, **{"X-CSRFToken": token}).status_code
found["ann deletes"] = [send(ann, "delete", own).status_code, ann.get(own).status_code]
print(json.dumps(found))
"""

pytest.importorskip("django")


def run(mode, folder):
    done = subprocess.run(
        [sys.executable, "-c", HOST, mode, str(folder / "chat.sqlite3")],
        env={**os.environ, "PYTHONPATH": str(SOURCE)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout.splitlines()[-1])


@pytest.fixture(scope="module")
def hosted(tmp_path_factory):
    return run("", tmp_path_factory.mktemp("hosted"))


@pytest.fixture(scope="module")
def local(tmp_path_factory):
    return run("standalone", tmp_path_factory.mktemp("local"))


SIGNED_IN = {
    "ann writes": 201,
    "ann lists": ["ann's"],
    "ann reads the old one": 404,
    "bob on ann's": [404] * 5,
    "ann's afterwards": ["ann's", ["hello"]],
    "no token": [200, 403, 403, 403, 403],
    "with token": 201,
    "ann deletes": [200, 404],
}


@pytest.mark.parametrize(("what", "expected"), SIGNED_IN.items(), ids=SIGNED_IN)
def test_a_session_is_its_users_own(hosted, what, expected):
    # Arrange
    # Act
    answer = hosted[what]
    # Assert
    assert answer == expected


@pytest.mark.parametrize(
    ("what", "expected"),
    [
        ("nobody lists", 401),
        ("nobody creates", 401),
        ("nobody reads the old one", 401),
        ("nobody on ann's", [401, 401]),
    ],
)
def test_a_host_shows_nothing_without_a_user(hosted, what, expected):
    # Arrange
    # Act
    answer = hosted[what]
    # Assert
    assert answer == expected


@pytest.mark.parametrize(
    ("what", "expected"),
    [
        ("nobody lists", ["old"]),
        ("nobody creates", 201),
        ("nobody reads the old one", 200),
        ("nobody on ann's", [404, 404]),
    ],
)
def test_a_single_user_process_goes_on_as_before(local, what, expected):
    # Arrange
    # Act
    answer = local[what]
    # Assert
    assert answer == expected
