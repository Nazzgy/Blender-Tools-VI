"""Build the optional second-slot companion from a pinned, ignored vicerpf checkout."""
import os
from pathlib import Path
import shutil
import subprocess

TOOLS = Path(__file__).resolve().parent
LOCAL = TOOLS.parent / ".local"
SRC = LOCAL / "vicerpf-src"
REV = "3fcd7f93028d3e6df10d2445b91c16e20fc8c748"
EXE = "vicerpf" + (".exe" if os.name == "nt" else "")
HOOK = """
        let slot_data = if std::env::var("BTVI_MODEL_SLOT").as_deref() == Ok("1") {
            model::second_lod(data, virt as usize)?
        } else { Some(data.to_vec()) };
        let Some(data) = slot_data.as_deref() else {
            eprintln!("BTVI_NO_SECOND_LOD");
            n.skipped += 1;
            return Ok(());
        };
"""


def material_support(text):
    # Reuse the pinned parser for texture references, retaining the shader index.
    start = text.index("fn shader_maps(")
    binding = text[start:text.index("\n}", start) + 2]
    binding = binding.replace("fn shader_maps", "fn btvi_maps").replace(
        "Vec<(u32, u64)>", "Vec<(usize, u32, u64)>").replace("out.push((p, t))", "out.push((i, p, t))")
    # Preserve the shader identity even on untextured masks and wheel instances.
    binding = binding.replace("        let (Some(texs), Some(params))", """
        if let Ok(shader) = r.u32(s) {
            out.push((i, 0, shader as u64));
        }
        let (Some(texs), Some(params))""")
    text = text.replace("pub struct Drawable {", "pub struct Drawable {\n    pub btvi_maps: Vec<(usize, u32, u64)>,")
    text = text.replace("Drawable { geometries, diffuse, bones,", """Drawable {
            btvi_maps: r.v(o + 0x10).map(|sg| btvi_maps(&r, sg)).unwrap_or_default(),
            geometries, diffuse, bones,""").replace("Drawable { geometries:", "Drawable { btvi_maps: vec![], geometries:")
    return text + "\n" + binding + "\n" + (TOOLS / "material_maps.rs").read_text(encoding="utf8")


def main():
    if not SRC.exists():
        subprocess.run(["git", "clone", "--depth", "1", "--branch", "v0.3.4",
                        "https://github.com/0x000NULL/vicerpf.git", SRC], check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SRC, text=True)
    if revision.strip() != REV or subprocess.check_output(["git", "status", "--porcelain"], cwd=SRC):
        raise SystemExit("Expected a clean vicerpf v0.3.4 checkout")
    model = SRC / "src/model.rs"
    convert = SRC / "src/convert.rs"
    vehicle = SRC / "src/vehicle.rs"
    originals = {p: p.read_bytes() for p in (model, convert, vehicle)}
    marker = "        let mut ds = if name.ends_with"
    text = convert.read_text(encoding="utf-8")
    if text.count(marker) != 1:
        raise SystemExit("Unexpected conversion code")
    try:
        model.write_text(material_support(model.read_text(encoding="utf8")) + "\n" +
                         (TOOLS / "second_lod.rs").read_text(encoding="utf8"), encoding="utf8")
        vehicle.write_text(vehicle.read_text(encoding="utf8").replace(
            "Drawable { geometries, diffuse: d.diffuse.clone()",
            "Drawable { btvi_maps: d.btvi_maps.clone(), geometries, diffuse: d.diffuse.clone()"), encoding="utf8")
        text = text.replace("    write(&with_ext(base, \"glb\"), &glb)", """
    if let Some(g) = game.as_ref() {
        model::write_maps(&ds, stores.get_or_insert_with(|| open_stores(&ctx.exe, g)), base)?;
    }
    write(&with_ext(base, "glb"), &glb)""")
        convert.write_text(text.replace(marker, HOOK + marker), encoding="utf-8")
        subprocess.run(["cargo", "build", "--release", "--locked", "--bin", "vicerpf", "-j", "8"],
                       cwd=SRC, check=True, env=dict(os.environ, CARGO_PROFILE_RELEASE_OPT_LEVEL="1"))
        dest = LOCAL / "vicerpf"
        dest.mkdir(exist_ok=True)
        shutil.copy2(SRC / "target/release" / EXE, dest / ("btvi-model" + Path(EXE).suffix))
        shutil.copy2(SRC / "LICENSE", dest / "LICENSE-vicerpf")
    finally:
        for path, data in originals.items():
            path.write_bytes(data)


if __name__ == "__main__":
    main()
