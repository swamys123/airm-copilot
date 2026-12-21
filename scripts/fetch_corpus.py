from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

DEFAULT_URL = (
    "https://www.mas.gov.sg/-/media/mas-media-library/publications/guidelines/"
    "mas-guidelines-on-artificial-intelligence-risk-management.pdf"
)
DEFAULT_OUTPUT = Path("data/corpus/Guidelines on Artificial Intelligence Risk Management.pdf")
DEFAULT_MANIFEST = Path("data/corpus/manifest.json")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, timeout: float = 60.0) -> bytes:
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        response = client.get(url)
        response.raise_for_status()
    content_type = response.headers.get("content-type", "").lower()
    if "pdf" not in content_type and not response.content.startswith(b"%PDF"):
        raise RuntimeError(
            f"Downloaded content is not a PDF (content-type={content_type or 'unknown'})"
        )
    return response.content


def fetch_corpus(
    url: str,
    output: Path,
    manifest: Path,
    *,
    accept_new_version: bool = False,
    timeout: float = 60.0,
) -> dict[str, str]:
    data = download(url, timeout)
    digest = sha256_bytes(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(parents=True, exist_ok=True)

    existing_manifest: dict[str, str] = {}
    if manifest.exists():
        existing_manifest = json.loads(manifest.read_text(encoding="utf-8"))
    existing_hash = existing_manifest.get("sha256")
    existing_url = existing_manifest.get("source_url")

    if existing_hash and existing_hash != digest:
        message = (
            f"Corpus hash changed: {existing_hash} -> {digest}. "
            "Use --accept-new-version to replace the existing PDF."
        )
        if not accept_new_version:
            raise RuntimeError(message)
        print(f"WARNING: {message}", file=sys.stderr)

    if existing_hash == digest and output.exists():
        print(f"Corpus unchanged: {output}")
        return existing_manifest

    with NamedTemporaryFile(dir=output.parent, delete=False) as temporary:
        temporary.write(data)
        temporary_path = Path(temporary.name)
    temporary_path.replace(output)

    record: dict[str, str] = {
        "document_name": "MAS Guidelines on Artificial Intelligence Risk Management",
        "source_url": url,
        "sha256": digest,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "version": digest[:12],
    }
    manifest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if existing_url and existing_url != url:
        print(f"WARNING: source URL changed: {existing_url} -> {url}", file=sys.stderr)
    print(f"Fetched corpus: {output} (sha256={digest})")
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch and provenance-tag the MAS corpus PDF.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--accept-new-version", action="store_true")
    parser.add_argument("--timeout", type=float, default=60.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        fetch_corpus(
            args.url,
            args.output,
            args.manifest,
            accept_new_version=args.accept_new_version,
            timeout=args.timeout,
        )
    except (RuntimeError, httpx.HTTPError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
