# ass-assets

External CC0 / Public Domain asset fetcher & stager for **ASS (Advanced Streaming Software)**.
No PNG, SVG, or font binaries are committed to `ass` or `ass-assets`; this subproject downloads (into `download/`), caches, filters, and stages 9-slice UI frame packs, fonts, and license files into `build/stage/` (then `install/ass-assets/`).

## Included Fonts

- **Inter** (4.1, OFL-1.1) — `https://github.com/rsms/inter`
- **JetBrains Mono** (2.304, OFL-1.1) — `https://github.com/JetBrains/JetBrainsMono`
- **Lucide Icons** (1.88.0, ISC) — `https://github.com/lucide-icons/lucide`

## Included artwork packs

All CC0 1.0 Universal unless specified.

- **Kenney UI Pack** — `https://kenney.nl/assets/ui-pack`
- **Kenney UI Pack: Pixel Adventure** — `https://kenney.nl/assets/ui-pack-pixel-adventure`
- **Kenney Fantasy UI Borders** — `https://kenney.nl/assets/fantasy-ui-borders`

## Metadata Format (`pack.json`)

Each staged pack directory contains a `pack.json` manifest:

```json
{
  "schema_version": 1,
  "id": "kenney_ui_pixel_adventure",
  "name": "Kenney UI Pack: Pixel Adventure",
  "license": "CC0-1.0",
  "project_home": "https://kenney.nl/assets/ui-pack-pixel-adventure",
  "frames": [
    {
      "id": "panel_grey",
      "name": "Panel Grey",
      "file": "panel_grey.png",
      "width": 48,
      "height": 48,
      "slice": [12, 12, 12, 12],
      "default_outset": [16, 24, 16, 16],
      "pixel_art": true,
      "title_slot": {
        "anchor": "top_left",
        "offset_px": [14, 4],
        "baseline_y_px": 18,
        "max_height_px": 16,
        "align": "left"
      }
    }
  ]
}
```

`title_slot` reserves window-title text attachment metadata (`anchor`, `offset_px`, `baseline_y_px`, `max_height_px`, `align`) for future Text sources and parent-linked layers.

## Usage

Managed via `ass/manage.py` (skipped in `--dist=distro` mode, where assets are provided by the `ass-assets` system package):

```bash
cd ../ass
./manage.py setup assets    # download packs & fonts into ass-assets/download/
./manage.py build assets    # stage 9slice/, fonts/, and licenses/ into ass-assets/build/stage/
./manage.py install assets  # install into install/ass-assets/
```
