"""上传接口的路径穿越防护。"""
from fastapi.testclient import TestClient

from app.api import server

client = TestClient(server.app)


def test_rejects_filename_with_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "updated_dir", tmp_path)
    r = client.post("/api/upload", data={"thread_id": "abc"},
                    files={"files": ("../../evil.py", b"print('pwned')")})
    assert r.status_code == 400
    assert not list(tmp_path.rglob("evil.py"))


def test_rejects_thread_id_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "updated_dir", tmp_path)
    r = client.post("/api/upload", data={"thread_id": "../../x"},
                    files={"files": ("a.txt", b"hi")})
    assert r.status_code == 400


def test_normal_upload_still_works(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "updated_dir", tmp_path)
    r = client.post("/api/upload", data={"thread_id": "abc-123"},
                    files={"files": ("报告.txt", "内容".encode())})
    assert r.status_code == 200
    assert (tmp_path / "session_abc-123" / "报告.txt").read_text(encoding="utf-8") == "内容"
