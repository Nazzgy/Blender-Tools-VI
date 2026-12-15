"""Import each decoded fragment in its own collection, preserving the game origin."""
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

from . import materials, profiles, rpf


def import_models(context, stem, files):
    view = context.view_layer
    original = view.active_layer_collection
    cache = {}
    previous = set(bpy.data.objects)
    collections = set(bpy.data.collections)
    parent = bpy.data.collections.new(stem)
    context.scene.collection.children.link(parent)
    parent["btvi_model"] = True
    try:
        anchor = bpy.data.objects.new(stem + " | Origin", None)
        anchor.empty_display_size = 0.25
        parent.objects.link(anchor)
        parent.btvi_anchor = anchor
        for i, (label, source, file) in enumerate(files):
            child = bpy.data.collections.new(f"{stem} | {label}")
            parent.children.link(child)
            child["rpf_path"] = source
            child["lod"] = label
            child["model_slot"] = int(label == "Low")
            view.active_layer_collection = view.layer_collection.children[parent.name].children[child.name]
            status = bpy.ops.import_scene.gltf(filepath=str(file), import_pack_images=True)
            if "FINISHED" not in status or not any(o.type == "MESH" for o in child.all_objects):
                raise ValueError(f"{label}: no mesh was imported")
            materials.attach(child, file, cache)
            for obj in list(child.all_objects):
                if obj.parent is None:
                    obj.parent = anchor
            view.active_layer_collection = original
            child.hide_viewport = child.hide_render = i != 0
        view.update()
        bpy.ops.object.select_all(action="DESELECT")
        visible = [o for o in parent.children[0].all_objects
                   if o.type == "MESH" and o.visible_get()]
        for obj in visible:
            obj.select_set(True)
        if visible:
            view.objects.active = max(visible, key=lambda o: len(o.data.vertices))
        return parent
    except Exception:
        view.active_layer_collection = original
        added = (set(bpy.data.objects) - previous) | (set(bpy.data.collections) - collections)
        bpy.data.batch_remove(ids=list(added))
        raise


def load(context, session, state, tool):
    selected = session.rows[state.index].path
    if session.term:
        stack, selected = rpf.split_result(selected)
        location = "/".join(stack)
        entries = rpf.listing(session.root, location, tool)
    else:
        location = "/".join(session.stack)
        entries = session.entries
    stem, sources = rpf.model_sources(session.root, tool, location, selected, entries)
    with TemporaryDirectory(prefix="btvi-") as tmp:
        files = rpf.convert_lods(session.root, tool, sources, Path(tmp))
        profile = None
        error = ""
        if "/vehicles_cars_" in location.lower():
            try:
                profile = profiles.read(session.root, tool, stem, Path(tmp), rpf.command)
            except Exception as exc:
                # A missing parts profile must not prevent a manual geometry import.
                error = str(exc)
        parent = import_models(context, stem, files)
        if profile:
            parent["btvi_profile"], parent["btvi_limits"], options = profile
            for key, limits in options.items():
                parent["btvi_" + key] = limits
        elif error:
            parent["btvi_error"] = error
        return parent
