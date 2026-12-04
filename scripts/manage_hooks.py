# ASS (Advanced Streaming Software) - manage.py per-project hooks
# This file is part of ASS.
#
# ASS is free software: you can redistribute it and/or modify it under the terms of the Affero GNU
# General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# ASS is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even
# the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the Affero GNU
# General Public License for more details.
#
# You should have received a copy of the Affero GNU General Public License along with ASS.
# If not, see <https://www.gnu.org/licenses/>
#
# Copyright 2026 ludolpif <ludolpif@ass-project.org> and ASS contributors.

import json
import logging
import os
import re
import shutil
import struct
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from manage_lib.build_helpers import get_project_install_dir
from manage_lib.utils import create_zip_archive, resolve_install_root

logger = logging.getLogger(__name__)


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return 0, 0

def _download_pack(url: str, dest_zip: Path) -> None:
    if dest_zip.is_file() and dest_zip.stat().st_size > 0:
        logger.info(f"[assets] Cached: {dest_zip.name}")
        return
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"[assets] Downloading {url} -> {dest_zip.name}")
    if shutil.which("curl"):
        subprocess.run(["curl", "-fsSL", "-o", str(dest_zip), url], check=True)
    else:
        urllib.request.urlretrieve(url, dest_zip)


def _stage_pack(pack: dict, zip_path: Path, out_root: Path) -> int:
    if not zip_path.is_file():
        logger.warning(f"[assets] Missing archive {zip_path}; run 'manage.py setup assets' first.")
        return 0
    keywords = [k.lower() for k in pack.get("include_keywords", [])]
    path_contains = pack.get("path_contains", [])
    max_frames = int(pack.get("max_frames", 20))
    outset_scale = float(pack.get("outset_scale", 1.0))

    frames = []
    used_names: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        pack_dir = Path(tmp) / pack["id"]
        pack_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for name in sorted(zf.namelist()):
                if name.endswith("/"):
                    continue
                lower = name.lower()
                fname_orig = Path(name).name
                # Preserve upstream license and .url files at pack root
                if lower.endswith(".url") or fname_orig.lower() in ("license.txt", "license.md", "license"):
                    (pack_dir / fname_orig).write_bytes(zf.read(name))
                    continue
                if not lower.endswith(".png"):
                    continue
                if path_contains and not all(p in name for p in path_contains):
                    continue
                base = Path(name).name.lower()
                if keywords and not any(k in base for k in keywords):
                    continue
                data = zf.read(name)
                w, h = _png_dimensions(data)
                if w < 16 or h < 16:
                    continue
                parts = [p for p in Path(name).parts[:-1] if p.lower() not in ("png", "default", "double", "tiles")]
                stem = Path(name).stem
                if parts and (Path(name).name in used_names or len(parts) == 1):
                    prefix = re.sub(r"[^a-z0-9]+", "_", parts[-1].lower()).strip("_")
                    fname = f"{prefix}_{stem}.png" if prefix else Path(name).name
                else:
                    fname = Path(name).name
                used_names.add(fname)
                (pack_dir / fname).write_bytes(data)
                margin = max(4, min(w, h) // 4)
                frames.append({
                    "id": Path(fname).stem,
                    "file": fname,
                    "width": w,
                    "height": h,
                    "slice": {"left": margin, "top": margin, "right": margin, "bottom": margin},
                    "default_outset": round(margin * outset_scale),
                    "pixel_art": bool(pack.get("pixel_art", False)),
                    "title_slot": pack.get("title_slot"),
                })
                if len(frames) >= max_frames:
                    break

        meta = {
            "schema_version": 1,
            "id": pack["id"],
            "name": pack["name"],
            "license": pack["license"],
            "source_url": pack["source_url"],
            "frames": frames,
        }
        (pack_dir / "pack.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        repack_note = (
            f"{pack['name']} (9-slice repack for ASS)\n"
            f"{'=' * 50}\n\n"
            f"This archive is a lightweight repack of '{pack['name']}' containing only\n"
            f"the 9-slice frame assets used by Advanced Streaming Software (ASS).\n\n"
            f"Original pack : {pack['source_url']}\n"
            f"License       : {pack['license']}\n\n"
            f"If you enjoy these assets, please consider supporting the creator:\n"
            f"  https://kenney.nl/donate\n"
        )
        (pack_dir / "README_REPACK.txt").write_text(repack_note, encoding="utf-8")
        out_root.mkdir(parents=True, exist_ok=True)
        create_zip_archive(pack_dir, out_root / f"{pack['id']}.zip")
    return len(frames)


def do_setup(context, proj, proj_dir: Path) -> None:
    manifest_path = proj_dir / "meta" / "9slice_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dl_dir = proj_dir / "downloads"
    for pack in manifest.get("packs", []):
        _download_pack(pack["download_url"], dl_dir / f"{pack['id']}.zip")


def do_install(context, proj, proj_dir: Path) -> None:
    manifest_path = proj_dir / "meta" / "9slice_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dl_dir = proj_dir / "downloads"

    if context.options.profile == "distro":
        cli_prefix = getattr(context.options, "install_prefix", None)
        root = resolve_install_root(Path("/usr"), cli_prefix)
        out_root = root / "share" / "ass" / "assets" / "9slice"
    else:
        out_root = get_project_install_dir(context, proj.name) / "9slice"

    total = 0
    for pack in manifest.get("packs", []):
        total += _stage_pack(pack, dl_dir / f"{pack['id']}.zip", out_root)
    logger.info(f"[assets] Staged {total} 9-slice frames into {out_root}")
