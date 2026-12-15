import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import publish  # noqa: E402


class Resp:
    def __init__(self, ok, text="", data=None):
        self.ok, self.text, self._data = ok, text, data or {}
        self.status_code = 200 if ok else 400

    def json(self):
        return self._data

    def raise_for_status(self):
        if not self.ok:
            raise publish.requests.HTTPError("400")


def _post():
    return {"type": "reel", "file": "x.mp4", "caption": "c", "branch": "people-media"}


def test_label_sent_when_enabled(monkeypatch):
    sent = []
    monkeypatch.setenv("IG_AI_LABEL", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(publish.SESSION, "post",
                        lambda url, data, timeout: sent.append(dict(data)) or Resp(True, data={"id": "1"}))
    assert publish.create_media_container("acc", "tok", _post(), False) == "1"
    assert sent[0]["is_ai_generated"] == "true"


def test_falls_back_without_label_if_rejected(monkeypatch):
    sent = []
    monkeypatch.setenv("IG_AI_LABEL", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")

    def fake(url, data, timeout):
        sent.append(dict(data))
        if "is_ai_generated" in data:
            return Resp(False, text='{"error":{"message":"Invalid parameter is_ai_generated"}}')
        return Resp(True, data={"id": "2"})

    monkeypatch.setattr(publish.SESSION, "post", fake)
    assert publish.create_media_container("acc", "tok", _post(), False) == "2"
    assert "is_ai_generated" not in sent[-1]


def test_no_label_by_default(monkeypatch):
    sent = []
    monkeypatch.delenv("IG_AI_LABEL", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(publish.SESSION, "post",
                        lambda url, data, timeout: sent.append(dict(data)) or Resp(True, data={"id": "3"}))
    publish.create_media_container("acc", "tok", _post(), False)
    assert "is_ai_generated" not in sent[0]
