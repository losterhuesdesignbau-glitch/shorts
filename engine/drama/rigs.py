"""Profi-Figuren (Blender Studio, CC-BY): Rain + Snow laden, posieren, Mimik steuern.
Credit: Rain Rig / Snow Rig (CC-BY) Blender Foundation | studio.blender.org
"""
import math
import os
from pathlib import Path

import bpy
from mathutils import Euler, Vector

CHARS = Path(os.environ.get('DRAMA_CHARS', '/home/claude/chars'))
FILES = {'rain': ('rain/rain.blend', 'CH-rain', 'RIG-rain'), 'snow': ('snow/Snow/snow_v4.2.blend', 'CH-snow', 'RIG-Snow')}

# Steuerknochen je Rig (gleiche Bedeutung, andere Namen)
BONES = {
    'rain': {'upperarm': 'FK-Upperarm.{s}', 'forearm': 'FK-Forearm.{s}', 'hand': 'FK-Hand.{s}', 'head': 'FK-Head', 'neck': 'FK-Neck',
             'chest': 'FK-Chest', 'spine': 'FK-Spine', 'eyes': 'TGT-Eyes', 'lid_up': 'MSTR-Eyelid_Upper.{s}', 'lid_lo': 'MSTR-Eyelid_Lower.{s}',
             'brow': 'MSTR-Eyebrow.{s}', 'corner': 'ACT-Lips_Corner.{s}', 'jaw': 'MSTR-Jaw', 'mouth': 'MSTR-Mouth', 'root': 'ROOT_Child',
             'clav': 'MSTR-Clavicle.{s}', 'cheek': 'CheekRaiser.{s}'},
    'snow': {'upperarm': 'FK-UpperArm.{s}', 'forearm': 'FK-Forearm.{s}', 'hand': 'FK-Wrist.{s}', 'head': 'FK-Head', 'neck': 'FK-Neck',
             'chest': 'FK-Chest', 'spine': 'FK-Spine', 'eyes': 'TGT-Eyes', 'lid_up': 'MSTR-Eyelid_Upper.{s}', 'lid_lo': 'MSTR-Eyelid_Lower.{s}',
             'brow': 'MSTR-Eyebrow.{s}', 'corner': 'ACT-Lips_Corner.{s}', 'jaw': 'Jaw', 'mouth': 'MSTR-Mouth', 'root': 'root',
             'clav': 'FK-Shoulder.{s}', 'cheek': 'CheekRaiser.{s}'},
}


def load(kind, name=None, loc=(0, 0, 0), rot_z=0.0):
    path, coll, rig = FILES[kind]
    lib = CHARS / path
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(lib), link=False) as (src, dst):
        dst.collections = [coll]
    c = dst.collections[0]
    bpy.context.scene.collection.children.link(c)
    # Bildpfade relativ zur Bibliothek auflösen
    for img in bpy.data.images:
        if img.filepath.startswith('//') and not img.packed_file:
            p = (lib.parent / img.filepath[2:]).resolve()
            if p.exists(): img.filepath = str(p)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE' and o.name.startswith(rig))
    # Widgets/Helfer nie rendern
    for o in new:
        if o.name.startswith(('WGT', 'META')) or 'helper' in o.name.lower() or 'deformer' in o.name.lower() or o.name.endswith('_nomask'):
            o.hide_render = True
    arm.location = loc; arm.rotation_euler = (0, 0, rot_z)
    ch = {'kind': kind, 'arm': arm, 'coll': c, 'objs': new, 'B': BONES[kind]}
    for b in arm.pose.bones:   # gespeicherte Posen der Datei zurücksetzen
        if b.name.startswith(('FK-', 'IK-', 'MSTR-', 'TGT-', 'ACT-', 'STR-')):
            b.location = (0, 0, 0); b.rotation_quaternion = (1, 0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)
    fk_mode(ch)
    return ch


def fk_mode(ch):
    """Arme/Beine auf FK schalten (Arme frei drehbar)."""
    pb = ch['arm'].pose.bones
    for holder in ('Properties', 'Properties_IKFK'):
        if holder in pb:
            for k in list(pb[holder].keys()):
                kl = k.lower()
                if kl.startswith('ik_') and ('upperarm' in kl or 'arm' in kl) and not any(x in kl for x in ('stretch', 'pole', 'parent', 'finger')):
                    v = pb[holder][k]
                    if isinstance(v, (int, float)): pb[holder][k] = type(v)(0)


def bone(ch, key, side=None):
    n = ch['B'][key].format(s=side or 'L')
    return ch['arm'].pose.bones.get(n)


def rot(ch, key, deg, side=None, mode='XYZ'):
    b = bone(ch, key, side)
    if b is None: return None
    b.rotation_mode = mode; b.rotation_euler = Euler([math.radians(d) for d in deg], mode); return b


def move(ch, key, vec, side=None):
    b = bone(ch, key, side)
    if b is None: return None
    b.location = Vector(vec); return b


def key(ch, f, keys=None):
    for b in ch['arm'].pose.bones:
        if keys and not any(b.name == ch['B'][k].format(s=s) for k in keys for s in ('L', 'R')): continue
        if b.location.length > 0 or b.rotation_mode != 'QUATERNION' or keys:
            try:
                b.keyframe_insert('location', frame=f)
                b.keyframe_insert('rotation_euler' if b.rotation_mode != 'QUATERNION' else 'rotation_quaternion', frame=f)
            except Exception: pass


def aim(ch, key, direction, side=None, update=True):
    """Knochen so drehen, dass er in Richtung `direction` (Welt, z. B. (0,0,-1) = nach unten) zeigt – rig-unabhängig."""
    b = bone(ch, key, side)
    if b is None: return None
    arm = ch['arm']
    if update: bpy.context.view_layer.update()
    d_local = (arm.matrix_world.to_3x3().inverted() @ Vector(direction)).normalized()
    M = b.matrix.copy(); cur = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
    q = cur.rotation_difference(d_local)
    R3 = q.to_matrix() @ M.to_3x3()
    N = R3.to_4x4(); N.translation = M.translation
    b.matrix = N
    if update: bpy.context.view_layer.update()
    return b


def arms_down(ch, spread=12, fwd=6, bend=12):
    """Natürliche Ruhepose: Arme hängen, leicht nach außen/vorn, Ellbogen etwas gebeugt."""
    for s, sx in (('L', 1), ('R', -1)):
        a = math.radians(spread); f = math.radians(fwd)
        aim(ch, 'upperarm', (sx * math.sin(a), -math.sin(f), -math.cos(a)), s)
        a2 = math.radians(spread * 0.6); f2 = math.radians(fwd + bend)
        aim(ch, 'forearm', (sx * math.sin(a2), -math.sin(f2), -math.cos(f2)), s)
