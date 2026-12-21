"""Blender UI for a single read-only, session-local archive browser."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bpy
from bpy.props import (CollectionProperty, EnumProperty, IntProperty,
                       PointerProperty, StringProperty)

from . import lods, rpf, stock_clone


class BTVI_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    game: StringProperty(name="Game folder", subtype="DIR_PATH")
    vocabulary: StringProperty(
        name="RPF9 vocabulary", subtype="FILE_PATH",
        description="Optional OpenRage vocabulary.txt. Overrides the included list on Scan folder")

    def draw(self, context):
        self.layout.prop(self, "game")
        self.layout.prop(self, "vocabulary")
        self.layout.label(text="Click Scan folder in RPF9 Explorer after changing the list.")


def name_paths(prefs):
    source = Path(__file__).with_name("vocabulary.txt")
    if prefs and prefs.vocabulary:
        source = Path(bpy.path.abspath(prefs.vocabulary))
    elif not source.is_file():
        return None, None
    if __package__.startswith("bl_ext."):
        folder = bpy.utils.extension_path_user(__package__)
    else:
        folder = bpy.utils.user_resource("DATAFILES", path="blender_tools_vi")
    return source, Path(folder) / "rpf9-names.bin" if folder else None


class BTVI_Row(bpy.types.PropertyGroup):
    kind: StringProperty()
    size_text: StringProperty()


def filter_rows(state, context):
    query = state.query.strip().casefold()
    session.rows = [row for row in session.entries
                    if query in row.path.casefold() or query in row.digest.lower()]
    session.rows = rpf.order_rows(session.rows, state.order, state.reverse, session.term)
    state.rows.clear()
    for entry in session.rows:
        item = state.rows.add()
        item.name = entry.path.rsplit("/", 1)[-1]
        item.kind = entry.kind
        item.size_text = size_label(entry.size) if entry.size >= 0 else entry.kind.upper()
    state.index = 0


class BTVI_State(bpy.types.PropertyGroup):
    config_index: IntProperty(name="Configuration", min=0, default=0)
    query: StringProperty(name="Search name, extension or hash", update=filter_rows,
                          options={"TEXTEDIT_UPDATE"})
    order: EnumProperty(name="Sort", items=[
        ("NAME", "Name", "Natural filename order, best matches first in global search"),
        ("TYPE", "Type", "Group by file extension"),
        ("SIZE", "Size", "Sort by bytes in the open archive"),
        ("PATH", "Path", "Sort by full path")], update=filter_rows)
    reverse: bpy.props.BoolProperty(name="Descending", update=filter_rows)
    game: StringProperty(name="Game folder", subtype="DIR_PATH")
    output: StringProperty(name="Extract to", subtype="DIR_PATH")
    rows: CollectionProperty(type=BTVI_Row)
    index: IntProperty(default=0)
    message: StringProperty()


class BTVI_UL_files(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        split = layout.split(factor=0.72)
        split.label(text=item.name, icon="FILE_FOLDER" if item.kind == "rpf" else "FILE")
        split.label(text=item.size_text)


def size_label(number):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if number < 1024:
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} PiB"


class Session:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.root = None
        self.stack = []
        self.term = ""
        self.entries = []
        self.rows = []
        self.name_status = ""

    def start(self, state, root, stack, export=None, term="", focus="", scan_paths=None):
        location = "/".join(stack)
        self.pending = root, stack, term, focus
        if scan_paths is not None:
            self.job = self.pool.submit(rpf.scan, root, *scan_paths)
            state.message = "Scanning archives and loading names…"
        elif term:
            self.job = self.pool.submit(rpf.find_all, root, term)
            state.message = "Searching known entries…"
        elif export is None:
            self.job = self.pool.submit(rpf.listing, root, location)
            state.message = "Reading archive list…"
        else:
            self.job = self.pool.submit(rpf.extract, root, location, self.rows[state.index],
                                        export)
            state.message = "Extracting…"

    def finish(self, state):
        job, self.job = self.job, None
        try:
            result = job.result()
        except Exception as error:
            state.message = "Error: " + str(error)
            return
        if isinstance(result, Path):
            state.message = "Saved " + result.name
            return
        if isinstance(result, tuple):
            result, self.name_status = result
        self.root, self.stack, self.term, focus = self.pending
        self.entries = result
        if self.term:
            state.order = "NAME"
            state.reverse = False
        state.query = focus
        if self.term:
            state.message = f"Search: {self.term} ({len(result):,} matches)"
            return
        state.message = f"{len(result):,} entries" if self.stack else f"{len(result)} RPF9 archives"


session = None


def poll_job():
    if not session.job.done():
        return 0.1
    wm = bpy.context.window_manager
    session.finish(wm.btvi_browser)
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()
    return None


def preferences(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


class BTVI_OT_browse(bpy.types.Operator):
    bl_idname = "btvi.browse"
    bl_label = "Browse RPF9"
    bl_options = {"INTERNAL"}
    action: EnumProperty(items=[(key, key.title(), "") for key in
                                ("SCAN", "OPEN", "BACK", "EXTRACT", "FIND", "LOCATE")])

    def execute(self, context):
        state = context.window_manager.btvi_browser
        if session.job:
            return {"CANCELLED"}
        prefs = preferences(context)
        stack = session.stack.copy()
        root = session.root
        export = None
        term = focus = ""
        if self.action == "FIND" and root and state.query.strip():
            term = state.query.strip().casefold()
        elif self.action == "SCAN":
            game = state.game or (prefs.game if prefs else "")
            if not game:
                self.report({"ERROR"}, "Choose a game folder first")
                return {"CANCELLED"}
            root, stack = Path(bpy.path.abspath(game)).resolve(), []
        elif self.action == "BACK" and (stack or session.term):
            if not session.term:
                stack.pop()
        elif 0 <= state.index < len(session.rows) and state.rows:
            item = session.rows[state.index]
            if session.term:
                if self.action != "LOCATE":
                    return {"CANCELLED"}
                stack, focus = rpf.split_result(item.path)
            elif self.action == "OPEN" and item.kind == "rpf":
                stack.append(item.path)
            elif self.action == "EXTRACT" and state.output and item.kind != "rpf":
                export = Path(bpy.path.abspath(state.output)).resolve()
            else:
                return {"CANCELLED"}
        else:
            return {"CANCELLED"}
        paths = name_paths(prefs) if self.action == "SCAN" else None
        session.start(state, root, stack, export, term, focus, paths)
        bpy.app.timers.register(poll_job, first_interval=0.1, persistent=True)
        return {"FINISHED"}


class BTVI_OT_import_lods(bpy.types.Operator):
    bl_idname = "btvi.import_lods"
    bl_label = "Import All LODs"
    bl_description = "Import matching ZFT variants and available vehicle batch mesh into separate collections"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        state = context.window_manager.btvi_browser
        return (context.mode == "OBJECT" and not session.job and bool(state.rows)
                and 0 <= state.index < len(session.rows) and session.rows[state.index].kind == "zft")

    def execute(self, context):
        state = context.window_manager.btvi_browser
        if context.window:
            context.window.cursor_set("WAIT")
        try:
            parent = lods.load(context, session, state)
            state.message = f"{parent.name}: " + ", ".join(c["lod"] for c in parent.children)
            self.report({"INFO"}, state.message)
            return {"FINISHED"}
        except Exception as error:
            state.message = "Error: " + str(error)
            self.report({"ERROR"}, state.message)
            return {"CANCELLED"}
        finally:
            if context.window:
                context.window.cursor_set("DEFAULT")


class BTVI_OT_stock_clone(bpy.types.Operator):
    bl_idname = "btvi.stock_clone"
    bl_label = "Prepare Stock Copy"
    bl_description = "Copy the original car fragments under a new package identity. No mesh edits or installation"
    bl_options = {"INTERNAL"}
    donor: StringProperty(options={"HIDDEN"})
    target: StringProperty(name="New model name", maxlen=24)
    directory: StringProperty(name="Output folder", subtype="DIR_PATH")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        layout.label(text=f"Stock donor: {self.donor}", icon="INFO")
        layout.label(text="Reads original files. Blender edits are excluded.")
        layout.label(text="Offline only. Does not install or spawn a car.")
        layout.prop(self, "target")
        layout.prop(self, "directory")

    def execute(self, context):
        if not session.root or session.job or not self.directory:
            self.report({"ERROR"}, "Scan the game and choose an output directory first")
            return {"CANCELLED"}
        try:
            directory = Path(bpy.path.abspath(self.directory)).resolve()
            result = stock_clone.prepare(session.root, self.donor, self.target, directory)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Prepared {result['target']}.o6veh · 0x{result['model_key']}")
        return {"FINISHED"}


class BTVI_PT_archives(bpy.types.Panel):
    bl_label = "RPF9 Explorer"
    bl_order = 1
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"

    def draw(self, context):
        state = context.window_manager.btvi_browser
        layout = self.layout
        layout.enabled = session.job is None
        layout.prop(state, "game")
        bar = layout.row(align=True)
        bar.operator("btvi.browse", text="Scan folder", icon="FILE_REFRESH").action = "SCAN"
        if session.stack or session.term:
            bar.operator("btvi.browse", text="Back", icon="BACK").action = "BACK"
            for part in ([] if session.term else session.stack):
                layout.label(text=part, icon="FILE_FOLDER")
        if state.message:
            for start in range(0, len(state.message), 38):
                layout.label(text=state.message[start:start+38])
        if session.name_status and not session.job:
            layout.label(text=session.name_status, icon="INFO")
        if session.root:
            search = layout.row(align=True)
            search.prop(state, "query", icon="VIEWZOOM", text="")
            if state.query:
                search.label(text=str(len(state.rows)))
            find = layout.row()
            find.enabled = len(state.query.strip()) >= 3
            find.operator("btvi.browse", text="Search known entries", icon="VIEWZOOM").action = "FIND"
            sort = layout.row(align=True)
            if session.term:
                for key in ("NAME", "TYPE", "PATH"):
                    sort.prop_enum(state, "order", key)
            else:
                sort.prop(state, "order")
            sort.prop(state, "reverse", text="", icon="TRIA_DOWN" if state.reverse else "TRIA_UP", toggle=True)
        if not state.rows or not (0 <= state.index < len(session.rows)):
            if state.query:
                layout.label(text="No matching files")
            return
        layout.template_list("BTVI_UL_files", "rpf", state, "rows", state, "index", rows=9, sort_lock=True)
        entry = session.rows[state.index]
        for start in range(0, len(entry.path), 36):
            layout.label(text=entry.path[start:start+36])
        if entry.kind == "zft":
            layout.prop(state, "config_index")
            layout.operator("btvi.import_lods", icon="IMPORT")
        if entry.digest:
            layout.label(text="Hash: " + entry.digest)
        if session.term:
            layout.operator("btvi.browse", text="Show in archive", icon="FILE_FOLDER").action = "LOCATE"
        elif entry.kind == "rpf":
            layout.operator("btvi.browse", text="Open archive", icon="FILE_FOLDER").action = "OPEN"
        else:
            layout.prop(state, "output")
            button = layout.row()
            button.enabled = bool(state.output)
            button.operator("btvi.browse", text="Extract selected", icon="EXPORT").action = "EXTRACT"


CLASSES = (BTVI_Preferences, BTVI_Row, BTVI_State, BTVI_UL_files,
           BTVI_OT_browse, BTVI_OT_import_lods, BTVI_OT_stock_clone, BTVI_PT_archives)


def register():
    global session
    session = Session()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.btvi_browser = PointerProperty(type=BTVI_State, options={"SKIP_SAVE"})


def unregister():
    global session
    if bpy.app.timers.is_registered(poll_job):
        bpy.app.timers.unregister(poll_job)
    session.pool.shutdown(wait=False, cancel_futures=True)
    session = None
    del bpy.types.WindowManager.btvi_browser
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
