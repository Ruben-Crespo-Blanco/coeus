"""Course-wide personal writing stays private, recoverable, and separate from grading."""

import hashlib
import io
import json
import zipfile

from backend.database import SCHEMA_VERSION, Database, encode
from tests.conftest import concept_ids, issue, make_pdf


def test_course_notebook_is_available_before_lessons_and_rejects_stale_writes(harness, course):
    client, app, _ = harness
    path = f"/api/courses/{course['id']}/notebook"
    assert client.get(path).json()["revision"] == 0
    initial = client.put(
        path, json={"body": "Personal connections across the course", "revision": 0}
    )
    assert initial.status_code == 200 and initial.json()["revision"] == 1
    stale = client.put(path, json={"body": "Stale tab", "revision": 0})
    assert stale.status_code == 409
    assert client.get(path).json()["body"] == "Personal connections across the course"
    first, second = concept_ids(course)
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    assert client.get(path).json()["body"] == initial.json()["body"]
    assert client.post(f"/api/concepts/{second}/lesson").status_code == 403
    with app.state.database.connect() as c:
        assert all(not row[0] for row in c.execute("SELECT mastered FROM concepts"))
    assert client.put(path, json={"body": "x" * 100001, "revision": 1}).status_code == 422


def test_course_notes_search_export_test_lock_and_trash(harness, course):
    client, _, _ = harness
    path = f"/api/courses/{course['id']}/notebook"
    client.put(path, json={"body": "My cross-course synthesis", "revision": 0})
    assert (
        "synthesis" in client.get("/api/notebook/export", params={"course_id": course["id"]}).text
    )
    assert client.get("/api/search?q=synthesis").json()[0]["url"].endswith("?notebook=1")
    assert client.get("/api/notebook/export?course_id=missing").status_code == 404
    assert client.get("/api/courses/missing/notebook").status_code == 404
    first = concept_ids(course)[0]
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    assert client.get(path).status_code == 423
    assert client.put(path, json={"body": "During exam", "revision": 1}).status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")
    client.delete(f"/api/courses/{course['id']}")
    assert client.get(path).status_code == 404
    assert not client.get("/api/search?q=synthesis").json()
    client.post(f"/api/trash/{course['id']}/restore")
    assert client.get(path).json()["body"] == "My cross-course synthesis"
    client.delete(f"/api/courses/{course['id']}")
    client.delete(f"/api/trash/{course['id']}")
    assert client.get(path).status_code == 404


def test_course_notebook_round_trip_and_schema_five_compatibility(harness, course):
    client, _, _ = harness
    path = f"/api/courses/{course['id']}/notebook"
    client.put(path, json={"body": "Saved course notebook", "revision": 0})
    raw = client.get("/api/backups/export").content
    preview = client.post("/api/backups/preview", files={"file": ("backup.zip", raw)}).json()
    client.put(path, json={"body": "Later edit", "revision": 1})
    assert (
        client.post("/api/backups/restore", json={"preview_id": preview["preview_id"]}).status_code
        == 200
    )
    assert client.get(path).json()["body"] == "Saved course notebook"
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        data = json.loads(archive.read("learning.json"))
    assert manifest["schema_version"] == SCHEMA_VERSION and data.pop("course_notebooks")
    manifest["schema_version"] = 5
    content = encode(data).encode()
    manifest["sha256"] = hashlib.sha256(content).hexdigest()
    previous = io.BytesIO()
    with zipfile.ZipFile(previous, "w") as archive:
        archive.writestr("learning.json", content)
        archive.writestr("manifest.json", encode(manifest))
    preview = client.post("/api/backups/preview", files={"file": ("old.zip", previous.getvalue())})
    assert preview.status_code == 200, preview.text
    client.post("/api/backups/restore", json={"preview_id": preview.json()["preview_id"]})
    assert client.get(path).json()["body"] == ""


def test_schema_five_notebook_upgrade_keeps_a_consistent_snapshot(tmp_path):
    database = Database(tmp_path / "coeus.sqlite3")
    database.initialize()
    with database.connect() as c:
        c.execute("DROP TABLE course_notebooks")
        c.execute("PRAGMA user_version=5")
    database.initialize()
    assert list((tmp_path / "backups").glob("before-course-notebook-*.sqlite3"))
    with database.connect() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert c.execute("SELECT COUNT(*) FROM course_notebooks").fetchone()[0] == 0


def test_course_filter_keeps_other_course_notes_and_bookmarks_separate(harness, course):
    client, _, _ = harness
    other = client.post(
        "/api/courses",
        files={"file": ("other.pdf", make_pdf())},
        data={"goal": "Another learning goal"},
    ).json()
    for selected, word in [(course, "First"), (other, "Second")]:
        client.put(
            f"/api/courses/{selected['id']}/notebook",
            json={"body": word + " synthesis", "revision": 0},
        )
        first = concept_ids(selected)[0]
        client.post(f"/api/concepts/{first}/lesson")
        client.post(f"/api/concepts/{first}/notebook", json={"body": word + " lesson note"})
    notes = client.get("/api/notebook", params={"course_id": course["id"]}).json()
    assert len(notes) == 1 and notes[0]["body"] == "First lesson note"
    exported = client.get("/api/notebook/export", params={"course_id": course["id"]}).text
    assert "First synthesis" in exported and "Second" not in exported
    results = client.get("/api/search", params={"q": "synthesis", "course_id": course["id"]}).json()
    assert len(results) == 1 and results[0]["snippet"] == "First synthesis"
