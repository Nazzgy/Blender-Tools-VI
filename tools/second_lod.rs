/// Project the second visual model list into the slot used by vicerpf.
/// Only change a private decoded copy. Leave the skeleton, shader group and
/// vehicle metadata in place, and keep the original wheel conversion path.
pub fn second_lod(bytes: &[u8], virt: usize) -> Result<Option<Vec<u8>>> {
    ensure!(virt <= bytes.len(), "invalid virtual block");
    let r = R { d: bytes, virt };
    let mut slot = None;
    for start in (0..virt.saturating_sub(0x60)).step_by(16) {
        let first = start + 0x50;
        if r.v(first).and_then(|l| r.models(l)).is_none() {
            continue;
        }
        if r.u64(start + 0x10)? != 0 && r.v(start + 0x10).is_none() {
            continue;
        }
        ensure!(slot.is_none(), "multiple drawables: secondary LOD is ambiguous");
        slot = Some(first);
    }
    let Some(first) = slot else { return Ok(None) };
    let second = first + 8;
    if r.u64(second)? == 0 || r.u64(first)? == r.u64(second)? {
        return Ok(None);
    }
    ensure!(r.v(second).and_then(|l| r.models(l)).is_some(), "invalid second model list");
    let mut result = bytes.to_vec();
    result.copy_within(second..second + 8, first);
    Ok(Some(result))
}
