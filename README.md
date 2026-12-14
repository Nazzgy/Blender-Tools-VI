# Blender Tools VI

Blender extension for planned GTA VI model import and export.

The initial build adds a **Blender Tools VI** tab in the 3D Viewport sidebar.
It displays the active mesh name and its vertex and polygon counts.
Game file readers and writers are still pending.

## Build and test

Run `python tools/build.py` with Python 3.11+ and Blender 4.5 LTS.
The script uses `BLENDER_EXE`, Blender on PATH, or the default Windows Steam installation.
It builds `dist/blender_tools_vi-0.1.0.zip` and tests the packaged code in a background
Blender process with factory settings.

## Install

In Blender, open **Edit → Preferences → Add-ons**, choose **Install from Disk**
from the dropdown and select the ZIP. Enable Blender Tools VI, then press **N** in
the 3D Viewport and open **Blender Tools VI**.

## Development

- Keep Blender UI and scene operations in `blender_tools_vi/`. Keep future format
  codecs independent of `bpy` so they can be tested in plain Python.
- The packaged extension must register and unregister twice without leaving
  its panel registered or modifying the scene.
- Keep personal game samples in the ignored `local-assets/` directory.
  Use synthetic fixtures for committed format tests.

Before editing or building, run `git rev-parse --show-toplevel` and `git status -sb`
to confirm the checkout is Blender Tools VI and the intended branch is active.
