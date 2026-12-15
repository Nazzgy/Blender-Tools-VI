/// Export explicitly identified shader parameters alongside the converted model.
pub fn write_maps(ds: &[Drawable], stores: &mut Stores, base: &Path) -> Result<()> {
    let dir = base.parent().context("missing GLB directory")?;
    let mut bindings = Vec::new();
    for (di, drawable) in ds.iter().enumerate() {
        for &(si, param, hash) in &drawable.btvi_maps {
            if param == 0 {
                bindings.push(json!({"material":format!("drawable{di}_shader{si}"),
                    "shader":format!("{hash:08x}")}));
                continue;
            }
            let usage = match param {
                0x1E77_BF4C => "BumpTex",
                0x2BB2_EDE8 => "Lyr0MaterialATex",
                0x3463_94EA => "Lyr0DiffuseTex",
                0x8E0D_63EE => "EmissiveTex",
                0xC6F4_6E79 => "SpecularTex",
                0x2C8D_7182 => "TintPaletteTex",
                _ => continue,
            };
            if !drawable.geometries.iter().any(|g| g.shader == si && !g.positions.is_empty()) {
                continue;
            }
            let stored = stores.stored(hash);
            let Some(idx) = stores.index.get(&stored) else { continue };
            let Some(t) = stores.stores[idx].textures.iter().find(|t| t.hash == stored) else { continue };
            let dxgi = t.dxgi;
            let file = dir.join(format!("{stored:016x}.png"));
            if !file.exists() {
                let Some(png) = stores.png(hash) else { continue };
                std::fs::create_dir_all(dir)?;
                std::fs::write(file, png)?;
            }
            bindings.push(json!({"material":format!("drawable{di}_shader{si}"),
                "usage":usage, "hash":format!("{hash:016x}"), "image":format!("{stored:016x}"), "dxgi":dxgi}));
        }
    }
    std::fs::create_dir_all(dir)?;
    std::fs::write(base.with_extension("maps.json"), serde_json::to_vec(&bindings)?)?;
    Ok(())
}
