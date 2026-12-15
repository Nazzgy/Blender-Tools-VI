"""Vehicle assembly metadata. All tables are read from the selected game folder."""
import re
import struct
from . import archive, profiles
from .metadata import PSO


def load(lib, name):
    return PSO(*lib.read(profiles.ARCHIVE, name, "zmt"))


def model_name(data, digest):
    for match in re.finditer(rb"([A-Za-z0-9_]{3,110})\.#[df][rt]", data):
        word = match[1].decode().lower()
        for start in range(min(len(word),8)):
            if archive.name64(word[start:]) == digest:
                return word[start:]
    return None


def recipe_rows(info, stem):
    """Join configurations by preset. Several models may share handling."""
    model = archive.name64(stem)
    presets = {info.val(p+fields[0xE6E17F14]) for p,fields in info.rows(0x78814510)
               if info.val(p+fields[0x9629979A],"Q") == model}
    for pos,fields in info.rows(0x51019114):
        if info.val(pos+fields[0x7204A391]) in presets:
            yield pos,fields


class Vehicle:
    def __init__(self, lib, stem, config, textures):
        self.lib = lib
        self.stem = stem
        self.palette = None
        self.paint = (.22,.23,.26)
        self.wheels = {}
        self.parts = []
        self.profile = None
        self.ratio = .7
        self.radius = None
        self.textures = textures
        self.variants = 0
        self.config = config
        self.warnings = []
        try:
            info = load(lib,stem+"/vehicleinfo")
        except KeyError:
            self.warnings.append("No vehicle metadata")
            return
        try:
            self.profile = profiles.read(info,load(lib,"_common/assetlods"))
        except (KeyError,StopIteration,ValueError):
            self.warnings.append("No matching LOD profile")
        recipes = [p for p,_ in recipe_rows(info,stem)]
        self.variants = len(recipes)
        if not recipes:
            return
        if not 0 <= config < len(recipes):
            raise ValueError(f"{stem}: select a configuration from 0 to {len(recipes)-1}")
        p = recipes[config]
        self.paint = tuple(v/255 for v in info.data[p+104:p+107])
        mods = set(info.values(p+32))
        common = load(lib,"common_vehicle")
        keys = set()
        for db in (info,common):
            elements = {db.val(pos+8):db.val(pos+32,"Q") for pos,_ in db.rows(0x77F2B89E)}
            for pos,_ in db.rows(0x0CAEF606):
                if db.val(pos+8) not in mods:
                    continue
                keys.update(db.values(pos+48))
                slot = {0x5FBD8E4D:"rim",0x85BE39BE:"tyre"}.get(db.val(pos+12))
                if slot:
                    for part in db.values(pos+32):
                        if part in elements:
                            self.wheels[slot] = elements[part]
                            break
        for pos,_ in common.rows(0x9A172293):
            if common.val(pos+8) in keys:
                ratio, radius = struct.unpack_from("<ff",common.data,pos+28)
                if 0.1 < ratio < 1:
                    self.ratio = ratio
                if 0.1 < radius < 2:
                    self.radius = radius
        try:
            self.parts = self.surfaces(load(lib,stem+"/vehicleinfostr"),common,keys)
        except (ValueError, KeyError, StopIteration, IndexError):
            self.warnings.append("No part palette")

    def surfaces(self, body, db, keys):
        def selected(kind):
            return [p for p,_ in db.rows(kind) if db.val(p+8) in keys]
        def records(kind):
            return {db.val(p+8):p for p,_ in db.rows(kind)}
        groups = {db.val(p+16):db.values(p+24,"B") for p in selected(0x6225734F)
                  if db.val(p+20) == 1}
        assignments = {db.val(p+16):struct.unpack_from("<III",db.data,p+20)
                       for p in selected(0xB94308F5)}
        finish = {db.val(p+16):db.val(p+20) for p in selected(0x1F6C6730)}
        colours = [body.val(p) for p,_ in body.rows(0x3D9AEF8B)]
        coats = [body.val(p+8) for p,_ in body.rows(0x3D9AEF8B)]
        surfaces = [body.val(p) for p,_ in body.rows(0xF5908771)]
        if min(len(colours),len(surfaces))<256:
            raise ValueError("Missing vehicle part bindings")
        for p in selected(0x501FF112):
            channel, group = struct.unpack_from("<II",db.data,p+16)
            for i in groups.get(group,[]):
                surface, colour, coat = assignments.get(channel,(0,0x26400A11,0))
                if db.data[p+28]:
                    colours[i] = colour
                if surface and db.data[p+29]:
                    surfaces[i] = surface
                if db.data[p+30]:
                    coats[i] = finish.get(channel,coat)
        rgb = records(0xF1379639)
        surfaces_by_id = records(0x9E4DE959)
        limits = records(0x307F162C)
        layers = records(0x2B84F07E)
        palette = self.textures.pixels(0xFBC2B8D31C2F4684)
        self.palette = palette
        result = []
        for i in range(256):
            sample = (0,0,0)
            c = rgb.get(colours[i])
            colour = self.paint
            painted = colours[i] == 0x26400A11
            if c and not painted:
                colour = tuple(x/255 for x in db.data[c+20:c+23])
                page,row = db.data[c+44],db.val(c+32)
                if not any(colour) and palette is not None and page<len(palette) and row<256:
                    colour = tuple(float(x)/255 for x in palette[page][row,64,:3])
                    sample = (1-(page*256+row+.5)/(256*len(palette)),1,0)
            m0,m1,r0,r1 = 0,0,.4,.6
            s = surfaces_by_id.get(surfaces[i])
            if s:
                pair = limits.get(db.val(s+32))
                if pair:
                    m0,m1,r0,r1 = struct.unpack_from("<4f",db.data,pair+12)
            coat = layers.get(coats[i])
            weight,rough = (1,.08) if painted else (0,.15)
            if coat and db.data[coat+16]:
                weight,rough = struct.unpack_from("<ee",db.data,coat+18)
            if painted:
                # The finish can override the base layer roughness independently
                # of the clear-coat lobe.
                if coat and db.data[coat+32]:
                    r0 = r1 = db.val(coat+36,"f")
                else:
                    r0 = r1 = .4
                rough = max(rough,.08)
            result.append(((*colour,1),(m0,r0,0),(m1,r1,0),(weight,rough,0),sample))
        return result

    def wheel(self, kind, suffix):
        loc = "levels.rpf/" + archive.WHEELS + ".rpf"
        digest = self.wheels[kind]
        raw, size = self.lib.read(loc,digest,"zdr")
        name = model_name(raw[:size],digest)
        if not name:
            for word in re.findall(rb"[a-z0-9_]{5,80}",raw[:size]):
                if archive.name64(word.decode()) == digest:
                    name = word.decode()
                    break
        if name and suffix:
            try:
                raw,size = self.lib.read(loc,name+suffix,"zdr")
            except KeyError:
                pass
        return name or kind, (raw,size)
