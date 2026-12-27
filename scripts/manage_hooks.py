# ASS Assets - manage.py per-project hooks (9-slice .zip repack + fonts)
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
import shutil
import re
import struct
import tempfile
import zipfile
from pathlib import Path

from manage_lib.builders.build_helpers import get_project_install_dir
from manage_lib.core.utils import create_zip_archive, download_file

logger = logging.getLogger(__name__)


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return 0, 0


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
                if fname_orig.lower().startswith(("license", "ofl", "copying")):
                    lic_dir = pack_dir / "licenses"
                    lic_dir.mkdir(parents=True, exist_ok=True)
                    (lic_dir / f"{pack['id']}_{fname_orig}").write_bytes(zf.read(name))
                    continue
                if lower.endswith(".url"):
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
            "project_home": pack["project_home"],
            "frames": frames,
        }
        (pack_dir / "pack.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        repack_note = (
            f"{pack['name']} (9-slice repack for ASS)\n"
            f"{'=' * 50}\n\n"
            f"This archive is a lightweight repack of '{pack['name']}' containing only\n"
            f"the 9-slice frame assets used by Advanced Streaming Software (ASS).\n\n"
            f"Original pack : {pack['project_home']}\n"
            f"License       : {pack['license']}\n\n"
            f"If you enjoy these assets, please consider supporting the creator:\n"
            f"  https://kenney.nl/donate\n"
        )
        (pack_dir / "README_REPACK.txt").write_text(repack_note, encoding="utf-8")
        out_root.mkdir(parents=True, exist_ok=True)
        create_zip_archive(pack_dir, out_root / f"{pack['id']}.zip")
    return len(frames)


def _stage_fonts(fonts_manifest: dict, dl_dir: Path, out_fonts: Path) -> int:
    out_fonts.mkdir(parents=True, exist_ok=True)
    count = 0
    for font in fonts_manifest.get("fonts", []):
        zip_path = dl_dir / f"font_{font['id']}.zip"
        if not zip_path.is_file():
            logger.warning(f"[assets] Missing font archive {zip_path}; run 'manage.py setup assets' first.")
            continue
        wanted = {f.lower() for f in font.get("files", [])}
        preserve_subdirs = bool(font.get("preserve_subdirs", False))
        strip_prefix = str(font.get("strip_prefix", ""))
        with zipfile.ZipFile(zip_path, "r") as zf:
            for name in sorted(zf.namelist()):
                if name.endswith("/"):
                    continue
                base = Path(name).name
                rel = name[len(strip_prefix) :] if (strip_prefix and name.startswith(strip_prefix)) else name
                if preserve_subdirs and rel.lower() in wanted:
                    dst = out_fonts / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(zf.read(name))
                    count += 1
                elif not preserve_subdirs and base.lower() in wanted:
                    (out_fonts / base).write_bytes(zf.read(name))
                    count += 1
                elif base.lower().startswith(("license", "ofl", "copying")):
                    lic_dir = out_fonts / "licenses"
                    lic_dir.mkdir(parents=True, exist_ok=True)
                    (lic_dir / f"{font['id']}_{base}").write_bytes(zf.read(name))
    return count


def do_setup(context, proj, proj_dir: Path) -> None:
    if context.options.dist == "distro":
        logger.info("[assets] Skipping downloads in distro mode (provided by ass-assets package).")
        return
    manifest = json.loads((proj_dir / "meta" / "9slice_manifest.json").read_text(encoding="utf-8"))
    dl_dir = context.paths.workspace_dir / "download"
    for pack in manifest.get("packs", []):
        download_file(pack["download_url"], dl_dir / f"{pack['id']}.zip", sha256=pack.get("sha256", ""))

    fonts_path = proj_dir / "meta" / "fonts_manifest.json"
    if fonts_path.is_file():
        fonts_manifest = json.loads(fonts_path.read_text(encoding="utf-8"))
        for font in fonts_manifest.get("fonts", []):
            download_file(font["download_url"], dl_dir / f"font_{font['id']}.zip", sha256=font.get("sha256", ""))


def do_make(context, proj, proj_dir: Path) -> None:
    if context.options.dist == "distro":
        logger.info("[assets] Skipping staging in distro mode (provided by ass-assets package).")
        return
    manifest = json.loads((proj_dir / "meta" / "9slice_manifest.json").read_text(encoding="utf-8"))
    dl_dir = context.paths.workspace_dir / "download"
    stage = proj_dir / "build" / "stage"
    if stage.exists():
        shutil.rmtree(stage)

    out_9slice = stage / "9slice"
    total = sum(_stage_pack(pack, dl_dir / f"{pack['id']}.zip", out_9slice) for pack in manifest.get("packs", []))
    logger.info(f"[assets] Staged {total} 9-slice frames into {out_9slice}")

    fonts_path = proj_dir / "meta" / "fonts_manifest.json"
    if fonts_path.is_file():
        n_fonts = _stage_fonts(json.loads(fonts_path.read_text(encoding="utf-8")), dl_dir, stage / "fonts")
        logger.info(f"[assets] Staged {n_fonts} font file(s) into {stage / 'fonts'}")


def do_install(context, proj, proj_dir: Path) -> None:
    if context.options.dist == "distro":
        logger.info("[assets] Skipping install in distro mode (provided by ass-assets package).")
        return
    stage = proj_dir / "build" / "stage"
    if not stage.is_dir():
        raise FileNotFoundError(f"[assets] Staged output not found at {stage}. Run 'manage.py build assets' first.")
    inst_dir = get_project_install_dir(context, proj.name)
    if inst_dir.exists():
        shutil.rmtree(inst_dir)
    shutil.copytree(stage, inst_dir, symlinks=True)
    root_lic = context.paths.workspace_dir / "ass-desktop" / "LICENSE"
    if (proj_dir / "LICENSE").is_file():
        shutil.copy2(proj_dir / "LICENSE", inst_dir / "LICENSE")
    elif root_lic.is_file():
        shutil.copy2(root_lic, inst_dir / "LICENSE")
    logger.info(f"[assets] Installed {stage} -> {inst_dir}")
