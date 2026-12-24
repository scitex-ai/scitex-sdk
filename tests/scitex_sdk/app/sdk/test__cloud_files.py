"""The cloud files against a server that answers as SciTeX Hub does.

A read is the plain bytes of the file, a write is a form with a file, a list
is ``{"entries": [...]}``, and a missing file is 404.
"""

import json
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import requests

from scitex_sdk.app.sdk import _client
from scitex_sdk.app.sdk._cloud_files import CloudFilesBackend, download

ROOT = "/platform/api/files/my_app/"


class _Files(BaseHTTPRequestHandler):
    def _answer(self, status, body=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _asked(self):
        address = urlsplit(self.path)
        return unquote(address.path).removeprefix(ROOT), parse_qs(address.query)

    def do_GET(self):
        name, query = self._asked()
        stored = self.server.stored
        if self.server.refuses:
            self._answer(self.server.refuses)
        elif query.get("project") != ["paper"]:
            self._answer(400)
        elif not name:
            wanted = query.get("ext", [""])[0]
            entries = [
                {"path": path, "type": "file"}
                for path in sorted(stored)
                if path.endswith(wanted)
            ]
            entries.append({"path": "figures", "type": "directory"})
            self._answer(
                200, json.dumps({"success": True, "entries": entries}).encode()
            )
        elif name in stored:
            self._answer(200, stored[name], "application/octet-stream")
        else:
            self._answer(404)

    def do_POST(self):
        name, _ = self._asked()
        body = self.rfile.read(int(self.headers["Content-Length"]))
        head = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
        form = BytesParser().parsebytes(head + body)
        parts = {
            part.get_param("name", header="Content-Disposition"): part.get_payload(
                decode=True
            )
            for part in (form.get_payload() if form.is_multipart() else [])
        }
        if parts.get("project") != b"paper":
            self._answer(400)
            return
        self.server.stored[name] = parts["file"]
        self._answer(201, b'{"success": true}')

    def do_DELETE(self):
        name, _ = self._asked()
        found = self.server.stored.pop(name, None) is not None
        self._answer(200 if found else 404, b'{"success": true}')

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    with ThreadingHTTPServer(("127.0.0.1", 0), _Files) as running:
        running.stored = {}
        running.refuses = None
        thread = Thread(target=running.serve_forever, daemon=True)
        thread.start()
        before = _client._default_client
        _client._default_client = _client.PlatformClient(
            base_url=f"http://127.0.0.1:{running.server_port}"
        )
        try:
            yield running
        finally:
            _client._default_client = before
            running.shutdown()
            thread.join()


@pytest.fixture
def cloud(server):
    return CloudFilesBackend("my_app", project="paper")


@pytest.mark.parametrize(
    "content", ["a,b\n1,2\n", '{"content": 1, "rows": [1, 2]}', "[1, 2]", "解析\n", ""]
)
def test_text_comes_back_as_it_was_written(cloud, content):
    # Arrange
    cloud.write("result.txt", content)
    # Act
    read = cloud.read("result.txt")
    # Assert
    assert read == content


def test_bytes_come_back_as_they_were_written(cloud):
    # Arrange
    cloud.write("plot.png", b"\x89PNG\r\n\x00\xff")
    # Act
    read = cloud.read("plot.png", binary=True)
    # Assert
    assert read == b"\x89PNG\r\n\x00\xff"


def test_download_of_a_json_file_gives_its_text(cloud):
    # Arrange
    cloud.write("table.json", '{"rows": 2}')
    # Act
    answer = download("my_app", "table.json", project="paper")
    # Assert
    assert answer == {"content": '{"rows": 2}'}


@pytest.mark.parametrize("name", ["notes #2.txt", "why?.txt", "100%.txt"])
def test_a_name_with_a_special_character_is_the_whole_name(server, cloud, name):
    # Arrange
    content = "mine"
    # Act
    cloud.write(name, content)
    # Assert
    assert server.stored == {name: b"mine"}


def test_list_names_the_files_and_not_the_folders(cloud):
    # Arrange
    cloud.write("a.csv", "1")
    # Act
    names = cloud.list()
    # Assert
    assert names == ["a.csv"]


def test_list_keeps_to_the_asked_extension(server, cloud):
    # Arrange
    server.stored.update({"a.csv": b"1", "b.json": b"2"})
    # Act
    names = cloud.list(extensions=[".json"])
    # Assert
    assert names == ["b.json"]


def test_rename_keeps_the_content(server, cloud):
    # Arrange
    server.stored["draft.json"] = b'{"rows": 2}'
    # Act
    cloud.rename("draft.json", "final.json")
    # Assert
    assert server.stored == {"final.json": b'{"rows": 2}'}


def test_rename_to_a_name_that_is_taken_is_refused(server, cloud):
    # Arrange
    server.stored.update({"draft.txt": b"new", "final.txt": b"old"})
    # Act
    rename = lambda: cloud.rename("draft.txt", "final.txt")
    # Assert
    with pytest.raises(FileExistsError):
        rename()


def test_copy_keeps_the_content(server, cloud):
    # Arrange
    server.stored["a.txt"] = b"hello world"
    # Act
    cloud.copy("a.txt", "b.txt")
    # Assert
    assert server.stored["b.txt"] == b"hello world"


def test_exists_is_true_for_a_file(server, cloud):
    # Arrange
    server.stored["a.txt"] = b""
    # Act
    found = cloud.exists("a.txt")
    # Assert
    assert found is True


def test_exists_is_false_for_a_missing_file(cloud):
    # Arrange
    name = "missing.txt"
    # Act
    found = cloud.exists(name)
    # Assert
    assert found is False


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_exists_does_not_take_a_refusal_for_a_missing_file(server, cloud, status):
    # Arrange
    server.refuses = status
    # Act
    ask = lambda: cloud.exists("a.txt")
    # Assert
    with pytest.raises(requests.HTTPError):
        ask()


@pytest.mark.parametrize("action", ["read", "delete"])
def test_a_missing_file_is_file_not_found(cloud, action):
    # Arrange
    use = getattr(cloud, action)
    # Act
    call = lambda: use("missing.txt")
    # Assert
    with pytest.raises(FileNotFoundError):
        call()
