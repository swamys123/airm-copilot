from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.fetch_corpus import fetch_corpus, sha256_bytes

PDF_DATA = b"%PDF-1.7\n1 0 obj\n"


def test_fetch_corpus_is_idempotent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "guidelines.pdf"
    manifest = tmp_path / "manifest.json"
    monkeypatch.setattr("scripts.fetch_corpus.download", lambda _url, timeout=60.0: PDF_DATA)

    first = fetch_corpus("https://example.test/guidelines.pdf", output, manifest)

    assert output.read_bytes() == PDF_DATA
    assert json.loads(manifest.read_text(encoding="utf-8"))["sha256"] == sha256_bytes(PDF_DATA)
    assert first["sha256"] == sha256_bytes(PDF_DATA)

    second = fetch_corpus("https://example.test/guidelines.pdf", output, manifest)
    assert second["sha256"] == sha256_bytes(PDF_DATA)


def test_fetch_corpus_refuses_changed_hash_unless_accepted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "guidelines.pdf"
    manifest = tmp_path / "manifest.json"
    monkeypatch.setattr("scripts.fetch_corpus.download", lambda _url, timeout=60.0: PDF_DATA)
    fetch_corpus("https://example.test/guidelines.pdf", output, manifest)

    monkeypatch.setattr(
        "scripts.fetch_corpus.download",
        lambda _url, timeout=60.0: PDF_DATA + b"changed",
    )
    with pytest.raises(RuntimeError, match="Corpus hash changed"):
        fetch_corpus("https://example.test/guidelines.pdf", output, manifest)

    accepted = fetch_corpus(
        "https://example.test/guidelines.pdf",
        output,
        manifest,
        accept_new_version=True,
    )
    assert accepted["sha256"] == sha256_bytes(PDF_DATA + b"changed")
