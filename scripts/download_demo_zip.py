#!/usr/bin/env python3
"""
Download and safely extract a user-provided Casualties: Unknown Demo .zip archive.

Supports:
  - Direct HTTPS .zip URLs (GitHub Releases, Catbox, Litterbox, Cloudflare R2, etc.)
  - GoFile share links (https://gofile.io/d/<id>)
  - Pixeldrain links (https://pixeldrain.com/u/<id>)
  - Dropbox share links (?dl=0 -> ?dl=1)
  - Google Drive file share links (including large-file confirmation bypass)

Performs ZIP magic-byte verification, Zip-Slip path traversal protection,
total extracted size limits, and locates CasualtiesUnknown.exe + globalgamemanagers.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple

USER_AGENT = "cep-demo-builder/1.20 (iOS AOT CI)"
MAX_ZIP_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB
MAX_EXTRACTED_BYTES = 3 * 1024 * 1024 * 1024  # 3 GiB


class DownloadError(RuntimeError):
    """Raised when downloading, validating, or extracting the Demo ZIP fails."""


def _make_opener() -> urllib.request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def _resolve_gofile(opener: urllib.request.OpenerDirector, url: str) -> Tuple[str, Dict[str, str]]:
    parsed = urllib.parse.urlparse(url)
    m = re.match(r"^/d/([A-Za-z0-9_-]+)", parsed.path)
    if not m:
        raise DownloadError(f"Unrecognized GoFile URL format: {url}")
    content_id = m.group(1)

    req = urllib.request.Request(
        "https://api.gofile.io/accounts",
        data=b"{}",
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with opener.open(req, timeout=30) as resp:
        acc_data = json.loads(resp.read().decode("utf-8"))
    if acc_data.get("status") != "ok" or "token" not in acc_data.get("data", {}):
        raise DownloadError(f"Failed to obtain GoFile guest token: {acc_data}")
    token = acc_data["data"]["token"]

    api_url = f"https://api.gofile.io/contents/{content_id}?wt=4fd6sg89d7s6"
    req2 = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    with opener.open(req2, timeout=30) as resp2:
        info = json.loads(resp2.read().decode("utf-8"))
    if info.get("status") != "ok":
        raise DownloadError(f"GoFile content lookup failed for {content_id}: {info}")

    children = info.get("data", {}).get("children", {})
    if isinstance(children, dict):
        items = list(children.values())
    elif isinstance(children, list):
        items = children
    else:
        items = []

    zip_candidates = [
        it for it in items
        if isinstance(it, dict) and str(it.get("name", "")).lower().endswith(".zip") and it.get("link")
    ]
    if not zip_candidates:
        zip_candidates = [it for it in items if isinstance(it, dict) and it.get("link")]
    if not zip_candidates:
        raise DownloadError(f"No downloadable file found inside GoFile folder {content_id}.")

    dl_link = zip_candidates[0]["link"]
    print(f"[download] Resolved GoFile file: {zip_candidates[0].get('name', 'archive.zip')}")
    return dl_link, {"Cookie": f"accountToken={token}"}


def _resolve_pixeldrain(url: str) -> Tuple[str, Dict[str, str]]:
    parsed = urllib.parse.urlparse(url)
    m = re.match(r"^/(?:u|api/file)/([A-Za-z0-9_-]+)", parsed.path)
    if not m:
        raise DownloadError(f"Unrecognized Pixeldrain URL format: {url}")
    return f"https://pixeldrain.com/api/file/{m.group(1)}", {}


def _resolve_dropbox(url: str) -> Tuple[str, Dict[str, str]]:
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    qs["dl"] = ["1"]
    new_query = urllib.parse.urlencode(qs, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=new_query)), {}


def _resolve_gdrive(url: str) -> Tuple[str, Dict[str, str]]:
    parsed = urllib.parse.urlparse(url)
    file_id: Optional[str] = None
    m = re.search(r"/file/d/([A-Za-z0-9_-]+)", parsed.path)
    if m:
        file_id = m.group(1)
    else:
        qs = urllib.parse.parse_qs(parsed.query)
        if "id" in qs and qs["id"]:
            file_id = qs["id"][0]
    if not file_id:
        raise DownloadError(f"Could not extract Google Drive file ID from URL: {url}")
    return (
        f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t",
        {},
    )


def resolve_download_target(opener: urllib.request.OpenerDirector, url: str) -> Tuple[str, Dict[str, str]]:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise DownloadError("demo_zip_url must be a valid https:// URL.")

    host = parsed.netloc.lower()
    if "gofile.io" in host:
        return _resolve_gofile(opener, url)
    if "pixeldrain.com" in host:
        return _resolve_pixeldrain(url)
    if "dropbox.com" in host or "dropboxusercontent.com" in host:
        return _resolve_dropbox(url)
    if "drive.google.com" in host:
        return _resolve_gdrive(url)
    return url.strip(), {}


def _stream_to_file(
    opener: urllib.request.OpenerDirector,
    url: str,
    headers: Dict[str, str],
    dest_zip: Path,
) -> bytes:
    req_headers = {"User-Agent": USER_AGENT, **headers}
    req = urllib.request.Request(url, headers=req_headers)
    with opener.open(req, timeout=120) as resp:
        magic = resp.read(4)
        if not magic:
            raise DownloadError("Downloaded response was empty.")
        # Handle Google Drive HTML virus-scan confirmation fallback if returned
        if magic.startswith(b"<") and "drive.google" in url or (magic[:1] == b"<" and "googleusercontent" in resp.geturl()):
            body = magic + resp.read(262144)
            text = body.decode("utf-8", errors="ignore")
            confirm_m = re.search(r'name="confirm"\s+value="([^"]+)"', text)
            uuid_m = re.search(r'name="uuid"\s+value="([^"]+)"', text)
            id_m = re.search(r'name="id"\s+value="([^"]+)"', text)
            if confirm_m and id_m:
                params = {"id": id_m.group(1), "export": "download", "confirm": confirm_m.group(1)}
                if uuid_m:
                    params["uuid"] = uuid_m.group(1)
                next_url = "https://drive.usercontent.google.com/download?" + urllib.parse.urlencode(params)
                return _stream_to_file(opener, next_url, headers, dest_zip)
            raise DownloadError(
                "Received HTML page instead of a ZIP file (link is not a direct file download or requires login)."
            )

        if magic[:2] != b"PK":
            preview = magic.decode("latin1", errors="replace")
            raise DownloadError(
                f"Downloaded payload is not a ZIP archive (first bytes={preview!r}). "
                "Make sure the URL points to a public direct .zip download."
            )

        total = len(magic)
        last_mb = 0
        with dest_zip.open("wb") as out:
            out.write(magic)
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ZIP_BYTES:
                    raise DownloadError(f"ZIP exceeds maximum allowed size ({MAX_ZIP_BYTES} bytes).")
                out.write(chunk)
                mb = total // (50 * 1024 * 1024)
                if mb > last_mb:
                    last_mb = mb
                    print(f"[download] {total / (1024 * 1024):.1f} MB downloaded...")
        print(f"[download] Finished downloading {total / (1024 * 1024):.2f} MB ZIP.")
    return magic


def safe_extract_zip(zip_path: Path, out_dir: Path) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_resolved = out_dir.resolve()

    total_uncompressed = 0
    extracted_count = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if not name or name.startswith("__MACOSX/") or "/__MACOSX/" in name:
                continue

            # Normalize Windows backslashes if ZIP was created carelessly
            rel_norm = name.replace("\\", "/")
            if rel_norm.startswith("/") or re.match(r"^[A-Za-z]:", rel_norm):
                raise DownloadError(f"Unsafe absolute path inside ZIP: {name}")

            target = (out_resolved / rel_norm).resolve()
            if target != out_resolved and not str(target).startswith(str(out_resolved) + os.sep):
                raise DownloadError(f"Zip-Slip path traversal rejected: {name}")

            if info.is_dir() or rel_norm.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue

            # Skip Windows Zone.Identifier alternate stream files if archived
            if target.name.endswith(":Zone.Identifier"):
                continue

            total_uncompressed += info.file_size
            if total_uncompressed > MAX_EXTRACTED_BYTES:
                raise DownloadError("ZIP extracted contents exceed maximum allowed quota (3 GiB).")

            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            extracted_count += 1

    print(f"[extract] Safely extracted {extracted_count} files ({total_uncompressed / (1024 * 1024):.2f} MB).")


def find_game_root(base: Path, max_depth: int = 3) -> Path:
    base = base.resolve()
    if (base / "CasualtiesUnknown.exe").is_file() and (base / "CasualtiesUnknown_Data" / "globalgamemanagers").is_file():
        return base

    queue: list[tuple[Path, int]] = [(base, 0)]
    while queue:
        cur, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        try:
            entries = sorted(p for p in cur.iterdir() if p.is_dir())
        except OSError:
            continue
        for sub in entries:
            if (
                (sub / "CasualtiesUnknown.exe").is_file()
                and (sub / "CasualtiesUnknown_Data" / "globalgamemanagers").is_file()
            ):
                return sub
            queue.append((sub, depth + 1))

    raise DownloadError(
        "ZIP extracted cleanly, but CasualtiesUnknown.exe + CasualtiesUnknown_Data/globalgamemanagers "
        f"were not found within {max_depth} directory levels under {base}."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Download and extract Demo ZIP safely.")
    parser.add_argument("--url", required=True, help="HTTPS link to zipped Casualties Unknown Demo folder")
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory to extract Demo files into")
    parser.add_argument("--root-file", type=Path, default=None, help="Optional file to write resolved game root path")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    zip_path = out_dir.parent / (out_dir.name + "_download.zip")
    out_dir.parent.mkdir(parents=True, exist_ok=True)

    try:
        opener = _make_opener()
        dl_url, headers = resolve_download_target(opener, args.url)
        print(f"[download] Fetching Demo ZIP archive...")
        _stream_to_file(opener, dl_url, headers, zip_path)
        safe_extract_zip(zip_path, out_dir)
        game_root = find_game_root(out_dir)
    except (DownloadError, urllib.error.URLError, zipfile.BadZipFile, OSError) as exc:
        print(f"DEMO DOWNLOAD FAILED:\n  {exc}", file=sys.stderr)
        return 1
    finally:
        if zip_path.exists():
            zip_path.unlink()

    print(f"[download] Resolved Steam Demo root: {game_root}")
    if args.root_file is not None:
        args.root_file.parent.mkdir(parents=True, exist_ok=True)
        args.root_file.write_text(str(game_root), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
