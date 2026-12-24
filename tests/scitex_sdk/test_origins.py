"""The recorded origin of a project file: right, or none at all."""

import hashlib
import json

import pytest

from scitex_sdk.host import AccessError
from scitex_sdk.origins import MAX_TEXT, Origin, origin_of

PDF = b"%PDF- monthly table"
URL = "https://example.org/jobs/2026-09.pdf"
FETCHED = {
    "url": URL,
    "file": "2026-09.pdf",
    "sha256": hashlib.sha256(PDF).hexdigest(),
    "publisher": "Labour Bureau",
    "title": "Jobs, September",
    "attribution": "Source: Labour Bureau, Jobs, September",
}
STATED = {"origin": {"text": "Handed over by the tourism section", "stated_by": "aki", "stated_at": "2026-12-23T01:00:00Z"}}


@pytest.fixture
def material(tmp_path):
    folder = tmp_path / "data/statistics/jobs"
    folder.mkdir(parents=True)
    (folder / "2026-09.pdf").write_bytes(PDF)
    (folder / "own.csv").write_text("month,ratio\n")

    def record(content):
        text = content if isinstance(content, str) else json.dumps(content)
        (folder / "source.json").write_text(text, encoding="utf-8")
        return tmp_path

    return record


def _of(root, name="2026-09.pdf"):
    return origin_of(root, f"data/statistics/jobs/{name}")


def test_a_fetched_file_has_its_publishers_words_and_address(material):
    assert _of(material(FETCHED)) == Origin(text="Source: Labour Bureau, Jobs, September", kind="fetched", url=URL)


@pytest.mark.parametrize(
    "without, text",
    [
        (["attribution"], "Labour Bureau Jobs, September"),
        (["attribution", "title"], "Labour Bureau"),
        (["attribution", "title", "publisher"], URL),
    ],
)
def test_a_fetched_file_says_what_is_known(material, without, text):
    assert _of(material({k: v for k, v in FETCHED.items() if k not in without})).text == text


def test_another_file_beside_a_fetched_one_is_not_the_publishers(material):
    assert _of(material(FETCHED), "own.csv") is None


def test_a_statement_does_not_stand_in_beside_a_fetched_file(material):
    assert _of(material({**FETCHED, **STATED}), "own.csv") is None


def test_a_file_changed_since_it_was_fetched_has_no_origin(material):
    root = material(FETCHED)
    (root / "data/statistics/jobs/2026-09.pdf").write_bytes(PDF + b" edited")
    assert _of(root) is None


@pytest.mark.parametrize("field", ["file", "sha256"])
def test_an_address_without_proof_is_no_origin(material, field):
    assert _of(material({k: v for k, v in FETCHED.items() if k != field})) is None


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "https://example.org/‮fdp", ["https://example.org"], 7])
def test_an_address_that_is_none_is_no_origin(material, url):
    assert _of(material({**FETCHED, "url": url})) is None


@pytest.mark.parametrize("name", ["2026-09.pdf", "own.csv"])
def test_a_statement_holds_for_the_whole_folder(material, name):
    assert _of(material(STATED), name) == Origin(
        text="Handed over by the tourism section", kind="stated", by="aki", at="2026-12-23T01:00:00Z"
    )


def test_a_statement_holds_in_folders_below_and_the_nearest_record_decides(material):
    root = material(STATED)
    below = root / "data/statistics/jobs/2025/old.csv"
    below.parent.mkdir()
    below.write_text("x")
    assert _of(root, "2025/old.csv").text == "Handed over by the tourism section"
    (below.parent / "source.json").write_text("{}")
    assert _of(root, "2025/old.csv") is None


def test_a_record_in_the_projects_root_says_nothing_about_its_files(tmp_path):
    (tmp_path / "source.json").write_text(json.dumps(STATED))
    (tmp_path / "data").mkdir()
    for name in ("own.csv", "data/own.csv"):
        (tmp_path / name).write_text("x")
        assert origin_of(tmp_path, name) is None


@pytest.mark.parametrize(
    "content",
    ["", "{", "[]", "null", "[" * 100_000, "{}", '{"origin": "a text"}', '{"origin": {"text": 5}}', '{"origin": {"text": " \\n "}}',
     '{"origin": {"text": "' + "a" * 300_000 + '"}}'],
    ids=["empty", "broken", "list", "null", "deep", "nothing", "no mapping", "number", "blank", "too large"],
)
def test_a_record_that_says_nothing_usable_is_no_origin(material, content):
    assert _of(material(content)) is None


def test_a_record_that_is_not_text_is_no_origin(material):
    root = material(STATED)
    (root / "data/statistics/jobs/source.json").write_bytes(b"\xff\xfe\x00{")
    assert _of(root) is None


def test_no_record_is_no_origin(material, tmp_path):
    assert _of(tmp_path) is None


def test_the_text_is_one_plain_line_of_limited_length(material):
    text = _of(material({"origin": {"text": "from‮ the\nsection\x00\ud800 " + "a" * 1000}})).text
    assert text.startswith("from the section a") and len(text) == MAX_TEXT


def test_a_record_does_not_describe_itself(material):
    assert _of(material(STATED), "source.json") is None


def test_a_name_written_in_the_other_unicode_form_is_the_same_file(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "データ.pdf").write_bytes(PDF)  # composed
    (folder / "source.json").write_text(json.dumps({**FETCHED, "file": "データ.pdf"}))
    assert origin_of(tmp_path, "data/データ.pdf").kind == "fetched"


@pytest.mark.parametrize("name", ["../outside.csv", "/etc/hostname", "data/statistics/jobs", "data/statistics/jobs/link.csv", "linked/own.csv"])
def test_a_name_that_is_no_file_of_the_project_is_refused(material, name):
    root = material(STATED)
    (root / "data/statistics/jobs/link.csv").symlink_to("own.csv")
    (root / "linked").symlink_to("data/statistics/jobs")
    with pytest.raises(AccessError):
        origin_of(root, name)


def test_a_record_that_is_a_link_is_refused(material, tmp_path_factory):
    root = material(STATED)
    record = root / "data/statistics/jobs/source.json"
    elsewhere = tmp_path_factory.mktemp("other") / "source.json"
    record.rename(elsewhere)
    record.symlink_to(elsewhere)
    with pytest.raises(AccessError):
        _of(root)


def test_a_missing_file_is_said(material):
    with pytest.raises(FileNotFoundError):
        _of(material(STATED), "none.csv")
