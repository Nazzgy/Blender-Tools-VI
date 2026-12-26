"""Confirm the public sample's saved bindings before supplying any paths."""

import importlib
import sys
import json
from pathlib import Path
import bpy


def check(scene, addon):
    cfg = scene.btvi_export
    assert cfg.template_free and not cfg.template_id
    assert (cfg.stem, cfg.source, cfg.output) == ("fordraptor", "", "")
    assert cfg.prefix == "Raptor" and cfg.authored
    assert cfg.armature.name == "Raptor | Rig" and len(cfg.armature.data.bones) == 17
    assert cfg.bounds.name == "Raptor collision" and len(cfg.bounds.objects) == 28
    assert len(addon.shader_ui.rig_ui.capture(cfg).shapes) == 28
    assert tuple(round(i, 3) for i in cfg.offset) == (0, 0, -0.93)
    assert (cfg.mid_limit, cfg.base_limit) == (1024, 512)
    data = json.loads(bpy.data.texts["Material study.json"].as_string())
    mats = bpy.data.materials
    assert len(mats) == len(data) == 104
    for m in mats:
        p = m.btvi_surface.preset
        assert p != "AUTO" and p == data[m.name]["preset"]
        assert addon.shader_ui.sp.PRESETS[p][1] == data[m.name]["effect"]
    assert mats["POLICE | Black White Livery"].btvi_surface.preset == "STANDARD"
    assert mats["glass.006 | Windows"].btvi_surface.preset == "GLASS"
    assert len(bpy.data.images) == 80 and all(i.packed_file and i.size[0] > 0 for i in bpy.data.images)
    assert not bpy.data.libraries and len(bpy.data.objects) == 769
    assert not any(t.name.startswith("VI Export") for t in bpy.data.texts)
    assert all(
        p.replace(chr(92), "/").startswith("//Textures/")
        for p in bpy.utils.blend_paths(absolute=False, packed=True)
    )
    for label in ("High", "Mid", "Low", "Base"):
        c = getattr(cfg, label.lower())
        assert c.name == "Raptor | " + label and len(c.objects) == 185
        for o in c.objects:
            assert (
                o.btvi_joint == o["part"] == o.vertex_groups[0].name
                and o.btvi_joint in cfg.armature.data.bones
            )
    print(
        "PASS: 104 explicit shader presets, 80 packed images, 740 rigid bindings, 17 bones, 28 shapes, four levels, paths blank",
        flush=True,
    )


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    path = Path(args[0]).resolve(strict=True)
    enabled = [
        a.module for a in bpy.context.preferences.addons if a.module.split(".")[-1] == "blender_tools_vi"
    ]
    if enabled:
        addon = importlib.import_module(enabled[0])
    else:
        root = Path(args[3]).resolve() if len(args) > 3 and args[3] != "--export" else Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root))
        addon = importlib.import_module("blender_tools_vi")
        addon.register()
    try:
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True)
        scene = bpy.context.scene
        check(scene, addon)
        if len(args) >= 2 and args[1] != "-":
            cfg = scene.btvi_export
            assert not cfg.source
            cfg.output = str(Path(args[1]).resolve())
            assert bpy.ops.btvi.export_vehicle(validate_only=True) == {"FINISHED"}
            if "--export" in args:
                assert bpy.ops.btvi.export_vehicle(validate_only=False) == {"FINISHED"}
                report = json.loads(bpy.data.texts["VI Export fordraptor"].as_string())
                assert {p.name for p in Path(cfg.output).iterdir()} == {
                    "fordraptor_hi.zft",
                    "fordraptor_mid.zft",
                    "fordraptor.zft",
                }
                assert report["levels"] == {"High": 657791, "Mid": 289677, "Low": 121686, "Base": 45285}
                assert len(report["bones"]) == 17 and len(report["collision"]) == 28
                print("PASS: three verified ZFTs without a template", flush=True)
    finally:
        if not enabled:
            addon.unregister()


if __name__ == "__main__":
    main()
