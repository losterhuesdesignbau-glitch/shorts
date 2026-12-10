"""Probe: realistische Menschen mit MPFB2 (MakeHuman für Blender, GPL; Assets CC0).
Installiert die Erweiterung aus mpfb.zip, legt die System-Assets ab, baut Frau + Mann (Rig cmu_mb), rendert Porträts.
  python mh_probe.py <mpfb.zip> <assets.zip> <out_dir>
"""
import importlib
import math
import os
import sys
import zipfile
from pathlib import Path

import bpy
from mathutils import Vector

ext_zip, assets_zip, out = sys.argv[1:4]
Path(out).mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.extensions.package_install_files(filepath=os.path.abspath(ext_zip), repo='user_default', enable_on_install=True)
PKG = 'bl_ext.user_default.mpfb'
udir = Path(bpy.utils.extension_path_user(PKG, create=True)) / 'data'
if not (udir / 'skins').exists():
    udir.mkdir(parents=True, exist_ok=True); zipfile.ZipFile(assets_zip).extractall(udir)
print('USERDATA', udir, sorted(p.name for p in udir.iterdir()))
HS = importlib.import_module(PKG + '.services.humanservice').HumanService
TS = importlib.import_module(PKG + '.services.targetservice').TargetService


def find(sub, ext, prefer=()):
    fs = sorted(str(p) for p in (udir / sub).rglob('*' + ext)) if (udir / sub).exists() else []
    for w in prefer:
        for f in fs:
            if w in Path(f).stem.lower(): return f
    return fs[0] if fs else None


for sub, ext in (('skins', '.mhmat'), ('hair', '.mhclo'), ('clothes', '.mhclo'), ('eyes', '.mhclo'), ('eyebrows', '.mhclo'), ('eyelashes', '.mhclo')):
    print('ASSETS', sub, [Path(p).stem for p in sorted((udir / sub).rglob('*' + ext))][:60] if (udir / sub).exists() else None)


def human(name, x, female):
    md = TS.get_default_macro_info_dict()
    md['gender'] = 0.0 if female else 1.0; md['age'] = 0.45; md['muscle'] = 0.55 if not female else 0.5
    md['weight'] = 0.5; md['proportions'] = 0.7; md['height'] = 0.5 if female else 0.6
    md['race'] = {'african': 0.15, 'asian': 0.15, 'caucasian': 0.7}
    bm = HS.create_human(macro_detail_dict=md); bm.name = name
    rig = HS.add_builtin_rig(bm, 'cmu_mb')
    HS.set_character_skin(find('skins', '.mhmat', ('young_caucasian_female' if female else 'young_caucasian_male', 'female' if female else 'male')), bm)
    for sub, typ, pref in (('eyes', 'Eyes', ('high-poly', 'brown')), ('eyebrows', 'Eyebrows', ('eyebrow010', 'eyebrow001')),
                           ('eyelashes', 'Eyelashes', ('eyelashes02', 'eyelashes01')), ('teeth', 'Teeth', ()), ('tongue', 'Tongue', ()),
                           ('hair', 'Hair', ('long01', 'ponytail01', 'bob02') if female else ('short02', 'short04', 'short01')),
                           ('clothes', 'Clothes', ('female_casualsuit01', 'female_casualsuit02') if female else ('male_casualsuit04', 'male_casualsuit01'))):
        f = find(sub, '.mhclo', pref)
        if f:
            try: HS.add_mhclo_asset(f, bm, asset_type=typ); print('ok', name, typ, Path(f).stem)
            except Exception as e: print('FEHLER', name, typ, e)
    (rig or bm).location.x = x
    if rig: print('BONES', name, [b.name for b in rig.data.bones][:120])
    return bm, rig


f_bm, f_rig = human('mia', 0.35, True)
m_bm, m_rig = human('jay', -0.35, False)
sc = bpy.context.scene
for nm, loc, e, col in (('k', (-1.2, -1.6, 2.2), 260, (1, .88, .75)), ('f', (1.6, -1.2, 1.4), 70, (.8, .88, 1)), ('r', (0.6, 1.6, 2.0), 220, (1, .85, .7))):
    l = bpy.data.lights.new(nm, 'AREA'); l.energy = e; l.size = 1.2; l.color = col
    o = bpy.data.objects.new(nm, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 1.4)) - o.location).to_track_quat('-Z', 'Y').to_euler()
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.06, .05, .045, 1)
bpy.ops.mesh.primitive_plane_add(size=10)
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = 50; sc.cycles.samples = 64
sc.cycles.use_denoising = True; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
for tag, x, z in (('mia', 0.35, 1.52), ('jay', -0.35, 1.62)):
    cam.lens = 85; cam.dof.use_dof = True; cam.dof.aperture_fstop = 2.8
    co.location = (x + 0.12, -1.25, z); tgt = Vector((x, 0, z - 0.06)); co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
    cam.dof.focus_distance = (tgt - co.location).length - 0.08
    r.filepath = f'{out}/{tag}.png'; bpy.ops.render.render(write_still=True)
cam.lens = 35; cam.dof.use_dof = False; co.location = (0, -4.2, 1.1); co.rotation_euler = (Vector((0, 0, 0.95)) - co.location).to_track_quat('-Z', 'Y').to_euler()
r.filepath = f'{out}/full.png'; bpy.ops.render.render(write_still=True)
