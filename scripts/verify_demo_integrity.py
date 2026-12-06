#!/usr/bin/env python3
"""
Demo Integrity Gate & Managed Pack Decryptor for C:Ep Demo (AppID 4576510).

Enforces strict separation from Paid Full Game (AppID 4576490) and anti-crack
hygiene, then unlocks patches/managed_ios_pack.enc using PBKDF2-HMAC-SHA256 +
HMAC-SHA256 + BLAKE2b key material derived strictly from the 4 official
Casualties: Unknown Demo (AppID 4576510) binaries.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import os
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from typing import Dict, Tuple

EXPECTED_APP_INFO = ("Orsoniks", "CasualtiesUnknown")
MAGIC = b"CEPDEMO1"
PERSON = b"CEPDEMO1"
PBKDF2_ITERS = 200_000
KEY_BINARIES = (
    "CasualtiesUnknown.exe",
    "UnityPlayer.dll",
    "CasualtiesUnknown_Data/Managed/Assembly-CSharp.dll",
    "CasualtiesUnknown_Data/globalgamemanagers",
)

CRACK_FILENAME_EXACT = {
    "steam_api64_o.dll",
    "steam_api64.cdx",
    "steam_api_o.dll",
    "steam_api.dll",
    "steamclient64.dll",
    "steamclient.dll",
    "steam_emu.ini",
    "codex.ini",
    "codex64.dll",
    "goldberg.json",
    "local_save.txt",
    "force_account_name.txt",
    "force_steamid.txt",
    "force_language.txt",
    "disable_networking.txt",
    "smartsteamemu.ini",
    "sse.ini",
    "cream_api.ini",
    "flt.ini",
    "tenoke.ini",
    "tenoke.dll",
    "rune.ini",
    "rune64.dll",
    "ali213.ini",
    "3dmgame.ini",
    "3dmgame.dll",
    "cpy.ini",
    "skidrow.ini",
    "onlinefix.ini",
    "onlinefix64.dll",
    "custom.ini",
    "valve.ini",
    "user_steam_id.txt",
    "steam_interfaces.txt",
    "achievements.json",
    "winmm.dll",
    "version.dll",
    "doorstop_config.ini",
}

CRACK_DIR_NAMES = {
    "steam_settings",
    "smartsteamemu",
    "onlinefix",
    "bepinex",
    "melonloader",
}

CRACK_BINARY_MARKERS = (
    b"Goldberg",
    b"Mr_Goldberg",
    b"SmartSteamEmu",
    b"TENOKE",
    b"OnlineFix",
    b"CreamAPI",
    b"ALI213",
    b"SKIDROW",
)

ALLOWED_X86_64_PLUGINS = {
    "lib_burst_generated.dll",
    "NativeNamedPipe.dll",
}


class DemoIntegrityError(RuntimeError):
    """Raised when Demo layout, Full-game rejection, or crypto gate fails."""


def sha256_bytes(path: Path) -> bytes:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.digest()


def _is_game_root(candidate: Path) -> bool:
    return (
        (candidate / "CasualtiesUnknown.exe").is_file()
        and (candidate / "CasualtiesUnknown_Data" / "globalgamemanagers").is_file()
    )


def find_game_root(base: Path, max_depth: int = 3) -> Path:
    base = base.resolve()
    if _is_game_root(base):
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
            if _is_game_root(sub):
                return sub
            queue.append((sub, depth + 1))

    raise DemoIntegrityError(
        f"Could not locate CasualtiesUnknown.exe and CasualtiesUnknown_Data/globalgamemanagers under {base}"
    )


def verify_stage1_demo_layout(pc_dir: Path) -> None:
    print("[stage 1/3] Verifying Casualties: Unknown Demo (AppID 4576510) layout & rejecting Full game...")

    # Explicit Full-game (4576490) Steamworks rejection
    full_steam_api = pc_dir / "CasualtiesUnknown_Data" / "Plugins" / "x86_64" / "steam_api64.dll"
    full_steamworks = pc_dir / "CasualtiesUnknown_Data" / "Managed" / "com.rlabrecque.steamworks.net.dll"
    if full_steam_api.exists() or full_steamworks.exists():
        raise DemoIntegrityError(
            "Detected Paid Full Game (AppID 4576490) Steamworks binaries "
            "(steam_api64.dll / com.rlabrecque.steamworks.net.dll). "
            "C:Ep Demo strictly accepts only the free Steam Demo (AppID 4576510). "
            "Use UmiLeaf/cep-ios-builder for the full game."
        )

    appid_txt = pc_dir / "steam_appid.txt"
    if appid_txt.is_file():
        val = appid_txt.read_text(encoding="utf-8", errors="ignore").strip()
        if val == "4576490":
            raise DemoIntegrityError(
                "Detected steam_appid.txt=4576490 (Paid Full Game). Use UmiLeaf/cep-ios-builder."
            )
        if val not in ("4576510", ""):
            raise DemoIntegrityError(f"Unexpected steam_appid.txt value '{val}' (expected 4576510).")

    required = [
        "CasualtiesUnknown.exe",
        "UnityPlayer.dll",
        "CasualtiesUnknown_Data/app.info",
        "CasualtiesUnknown_Data/globalgamemanagers",
        "CasualtiesUnknown_Data/Managed/Assembly-CSharp.dll",
        "CasualtiesUnknown_Data/Lang/EN.json",
        "CasualtiesUnknown_Data/Plugins/x86_64/lib_burst_generated.dll",
        "CasualtiesUnknown_Data/Plugins/x86_64/NativeNamedPipe.dll",
    ]
    for rel in required:
        if not (pc_dir / rel).is_file():
            raise DemoIntegrityError(f"Missing official Steam Demo file: {rel}")

    app_info_lines = tuple(
        line.strip()
        for line in (pc_dir / "CasualtiesUnknown_Data" / "app.info").read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    if app_info_lines != EXPECTED_APP_INFO:
        raise DemoIntegrityError(f"Unexpected app.info {app_info_lines} (expected {EXPECTED_APP_INFO}).")

    plugins_dir = pc_dir / "CasualtiesUnknown_Data" / "Plugins" / "x86_64"
    actual_plugins = {p.name for p in plugins_dir.iterdir() if p.is_file()}
    unexpected_plugins = actual_plugins - ALLOWED_X86_64_PLUGINS
    if unexpected_plugins:
        raise DemoIntegrityError(f"Unexpected x86_64 plugins detected: {sorted(unexpected_plugins)}")

    ggm_head = (pc_dir / "CasualtiesUnknown_Data" / "globalgamemanagers").read_bytes()[:256]
    if b"2022.3." not in ggm_head:
        raise DemoIntegrityError("globalgamemanagers does not carry expected Unity 2022.3 version stamp.")

    for root, dirs, files in os.walk(pc_dir):
        for d in dirs:
            if d.lower() in CRACK_DIR_NAMES:
                raise DemoIntegrityError(f"Disallowed crack/mod loader directory detected: {Path(root) / d}")
        for fn in files:
            low = fn.lower()
            if low in CRACK_FILENAME_EXACT or low.startswith("onlinefix"):
                raise DemoIntegrityError(f"Disallowed emulator/loader artifact detected: {Path(root) / fn}")

    for rel in ("CasualtiesUnknown.exe", "UnityPlayer.dll"):
        blob = (pc_dir / rel).read_bytes()
        for marker in CRACK_BINARY_MARKERS:
            if marker in blob:
                raise DemoIntegrityError(
                    f"Crack/emulator signature '{marker.decode('ascii', errors='ignore')}' found in {rel}"
                )

    print("  OK: Free Steam Demo (AppID 4576510) structure verified; no Full game or tampered artifacts.")


def _derive_keys(pc_dir: Path, salt: bytes) -> Tuple[bytes, bytes]:
    parts = []
    for rel in KEY_BINARIES:
        p = pc_dir / rel
        if not p.is_file():
            raise DemoIntegrityError(f"Missing binary for key derivation: {p}")
        parts.append(sha256_bytes(p))
    master = hashlib.pbkdf2_hmac("sha256", b"".join(parts), salt, PBKDF2_ITERS, dklen=64)
    return master[:32], master[32:]


def _blake2b_keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(
            hashlib.blake2b(
                struct.pack("<Q", counter),
                key=enc_key,
                person=PERSON,
                salt=nonce,
                digest_size=64,
            ).digest()
        )
        counter += 1
    return bytes(out[:length])


def verify_stage2_decrypt_pack(pc_dir: Path, pack_path: Path) -> bytes:
    print("[stage 2/3] Deriving cryptographic key from 4 official Demo binaries & verifying HMAC...")
    blob = pack_path.read_bytes()
    if len(blob) < 72 or blob[:8] != MAGIC:
        raise DemoIntegrityError(f"Corrupt or invalid encrypted Demo pack header: {pack_path}")

    salt = blob[8:24]
    nonce = blob[24:40]
    ciphertext = blob[40:-32]
    tag = blob[-32:]

    enc_key, mac_key = _derive_keys(pc_dir, salt)
    expected_tag = hmac.new(mac_key, blob[:-32], hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise DemoIntegrityError(
            "HMAC authentication FAILED while unlocking patches/managed_ios_pack.enc! "
            "The supplied files do not match the official Steam Demo (AppID 4576510) release "
            "(either Paid Full Game 4576490, tampered/cracked files, or an unsupported build version)."
        )

    ks = _blake2b_keystream(enc_key, nonce, len(ciphertext))
    compressed = bytes(a ^ b for a, b in zip(ciphertext, ks))
    try:
        zip_bytes = zlib.decompress(compressed)
    except zlib.error as exc:
        raise DemoIntegrityError(f"Pack decompression failed after authentication: {exc}") from exc

    print("  OK: Official Steam Demo (AppID 4576510) binaries authenticated and pack decrypted.")
    return zip_bytes


def verify_stage3_assemble_managed(
    zip_bytes: bytes,
    pc_dir: Path,
    ios_support_dir: Path,
    out_managed_dir: Path,
) -> Dict[str, str]:
    print("[stage 3/3] Reassembling 118 Demo Managed DLLs and validating SHA-256 manifest...")
    if out_managed_dir.exists():
        shutil.rmtree(out_managed_dir)
    out_managed_dir.mkdir(parents=True, exist_ok=True)

    steam_managed = pc_dir / "CasualtiesUnknown_Data" / "Managed"

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        manifest_sha: Dict[str, str] = manifest["manifest_sha256"]

        for dll_name in manifest["custom_dll_names"]:
            (out_managed_dir / dll_name).write_bytes(zf.read(f"custom/{dll_name}"))

        for dll_name in manifest["steam_managed_files"]:
            src = steam_managed / dll_name
            if not src.is_file():
                raise DemoIntegrityError(f"Missing vanilla Steam Demo Managed DLL: {src}")
            shutil.copy2(src, out_managed_dir / dll_name)

        for dll_name, rel_path in manifest["ios_support_dll_map"].items():
            src = ios_support_dir / rel_path
            if not src.is_file():
                raise DemoIntegrityError(f"Missing Unity iOS Support DLL: {src}")
            shutil.copy2(src, out_managed_dir / dll_name)

    assembled = sorted(p.name for p in out_managed_dir.glob("*.dll"))
    expected = sorted(manifest_sha.keys())
    if assembled != expected:
        raise DemoIntegrityError(
            f"Assembled DLL count/name mismatch: got {len(assembled)}, expected {len(expected)}"
        )

    for dll_name, expected_hex in manifest_sha.items():
        actual_hex = sha256_bytes(out_managed_dir / dll_name).hex()
        if actual_hex != expected_hex:
            raise DemoIntegrityError(
                f"SHA-256 mismatch on reassembled {dll_name}: {actual_hex} != {expected_hex}"
            )

    print(f"  OK: All {len(assembled)} Demo Managed DLLs verified 100% by SHA-256.")
    return manifest_sha


def run_verification(
    pc_dir: Path,
    pack_path: Path,
    ios_support_dir: Path | None = None,
    out_managed_dir: Path | None = None,
) -> Path:
    root = find_game_root(pc_dir)
    verify_stage1_demo_layout(root)
    zip_bytes = verify_stage2_decrypt_pack(root, pack_path)

    if out_managed_dir is not None:
        if ios_support_dir is None:
            raise DemoIntegrityError("--ios-support is required when --out-managed is specified.")
        verify_stage3_assemble_managed(zip_bytes, root, ios_support_dir, out_managed_dir)
    else:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            print(f"[stage 3/3] Pack manifest valid ({manifest['total_dlls']} DLL entries verified in dry-run).")

    return root


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify official Steam Demo (AppID 4576510) binaries and unlock iOS Managed pack."
    )
    parser.add_argument("--pc-dir", type=Path, required=True, help="Path to Casualties Unknown Demo directory (or parent)")
    parser.add_argument(
        "--pack",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "patches" / "managed_ios_pack.enc",
        help="Path to managed_ios_pack.enc",
    )
    parser.add_argument("--ios-support", type=Path, default=None, help="Path to Unity iOS Support root")
    parser.add_argument("--out-managed", type=Path, default=None, help="Output directory for assembled Managed DLLs")
    parser.add_argument("--print-root-only", action="store_true", help="Locate and print Demo game root and exit")
    args = parser.parse_args()

    try:
        if args.print_root_only:
            print(find_game_root(args.pc_dir))
            return 0
        run_verification(
            pc_dir=args.pc_dir.resolve(),
            pack_path=args.pack.resolve(),
            ios_support_dir=args.ios_support.resolve() if args.ios_support else None,
            out_managed_dir=args.out_managed.resolve() if args.out_managed else None,
        )
    except DemoIntegrityError as exc:
        print(f"DEMO INTEGRITY GATE REJECTED BUILD:\n  {exc}", file=sys.stderr)
        return 1

    print("[verify] ALL 3 DEMO INTEGRITY STAGES PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
