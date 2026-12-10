"""Echte Bewegungen (CMU Motion Capture, frei für alle Zwecke) auf Rain/Snow übertragen.

BVH wird selbst eingelesen (Vorwärtskinematik in numpy), dann wird pro Frame die Welt-Rotation jedes Quell-Gelenks
relativ zur Ruhepose auf die passenden FK-Regler übertragen (beide Ruheposen ≈ T-Pose). Hüfte inkl. Wegstrecke.
Quelle: mocap.cs.cmu.edu (BVH-Konvertierung cgspeed, Spiegel: github.com/meshula/cmu-mocap)
"""
import math
import os
import urllib.request
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

MOCAP_DIR = Path(os.environ.get('DRAMA_MOCAP', '/home/claude/meshula/cmu-mocap/data'))
RAW = 'https://raw.githubusercontent.com/meshula/cmu-mocap/master/data/{sub}/{clip}.bvh'

MAP = {   # CMU-Gelenk → Regler (Rain, Snow)
    'Hips': ('MSTR-Pelvis', 'TORSO-Spine'), 'LowerBack': ('FK-Spine', 'FK-Spine'), 'Spine': ('FK-RibCage', 'FK-RibCage'),
    'Spine1': ('FK-Chest', 'FK-Chest'), 'Neck1': ('FK-Neck', 'FK-Neck'), 'Head': ('FK-Head', 'FK-Head'),
    'LeftShoulder': ('MSTR-Clavicle.L', 'FK-Shoulder.L'), 'LeftArm': ('FK-Upperarm.L', 'FK-UpperArm.L'),
    'LeftForeArm': ('FK-Forearm.L', 'FK-Forearm.L'), 'LeftHand': ('FK-Hand.L', 'FK-Wrist.L'),
    'RightShoulder': ('MSTR-Clavicle.R', 'FK-Shoulder.R'), 'RightArm': ('FK-Upperarm.R', 'FK-UpperArm.R'),
    'RightForeArm': ('FK-Forearm.R', 'FK-Forearm.R'), 'RightHand': ('FK-Hand.R', 'FK-Wrist.R'),
    'LeftUpLeg': ('FK-Thigh.L', 'FK-Thigh.L'), 'LeftLeg': ('FK-Shin.L', 'FK-Knee.L'), 'LeftFoot': ('FK-Foot.L', 'FK-W-Foot.L'),
    'RightUpLeg': ('FK-Thigh.R', 'FK-Thigh.R'), 'RightLeg': ('FK-Shin.R', 'FK-Knee.R'), 'RightFoot': ('FK-Foot.R', 'FK-W-Foot.R'),
}
LEVELS = [['Hips'], ['LowerBack', 'LeftUpLeg', 'RightUpLeg'], ['Spine', 'LeftLeg', 'RightLeg'], ['Spine1', 'LeftFoot', 'RightFoot'],
          ['Neck1', 'LeftShoulder', 'RightShoulder'], ['Head', 'LeftArm', 'RightArm'], ['LeftForeArm', 'RightForeArm'], ['LeftHand', 'RightHand']]

# BVH (Y oben, Blick +Z) → Blender (Z oben): (x, y, z) → (x, −z, y)
P = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)


def clip_path(clip):
    sub = clip.split('_')[0].zfill(3); p = MOCAP_DIR / sub / f'{clip}.bvh'
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(RAW.format(sub=sub, clip=clip), p)
    return p


def _rot(axis, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    if axis == 'X': return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == 'Y': return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class BVH:
    def __init__(self, path):
        txt = Path(path).read_text().split('MOTION')
        toks = txt[0].split(); self.joints = []; stack = []; i = 0
        while i < len(toks):
            t = toks[i]
            if t in ('ROOT', 'JOINT'):
                j = {'name': toks[i + 1], 'parent': stack[-1] if stack else None}; self.joints.append(j); cur = j; i += 2
            elif t == 'End':
                cur = {'name': None, 'parent': stack[-1] if stack else None, 'end': True}; i += 2
            elif t == '{': stack.append(len(self.joints) - 1 if not cur.get('end') else stack[-1]); i += 1
            elif t == '}': stack.pop(); i += 1
            elif t == 'OFFSET':
                if not cur.get('end'): cur['offset'] = np.array([float(x) for x in toks[i + 1:i + 4]])
                i += 4
            elif t == 'CHANNELS':
                n = int(toks[i + 1]); cur['channels'] = toks[i + 2:i + 2 + n]; i += 2 + n
            else: i += 1
        lines = txt[1].strip().split('\n')
        self.n = int(lines[0].split()[1]); self.dt = float(lines[1].split()[2])
        self.data = np.array([[float(x) for x in ln.split()] for ln in lines[2:2 + self.n]])
        self.idx = {j['name']: k for k, j in enumerate(self.joints)}
        # Hüfthöhe aus Beinlängen (Ruhepose)
        leg = 0.0; k = self.idx['LeftFoot']
        while self.joints[k]['name'] != 'Hips':
            leg += abs(self.joints[k]['offset'][1]); k = self.joints[k]['parent']
        self.hip_h = leg
        # Ruherichtung je Gelenk (zum Kind-Gelenk), Blender-Achsen
        CHILD = {'Spine1': 'Neck', 'Hips': None, 'Head': None}
        self.rest_dir = {}
        for j in self.joints:
            want = CHILD.get(j['name'], '')
            if want is None: continue
            kids = [c for c in self.joints if c['parent'] is not None and self.joints[c['parent']]['name'] == j['name']]
            kid = next((c for c in kids if c['name'] == want), kids[0] if kids else None)
            if kid is not None and np.linalg.norm(kid['offset']) > 1e-6:
                v = P @ kid['offset']; self.rest_dir[j['name']] = v / np.linalg.norm(v)

    def pose(self, fi):
        """Welt-Rotationen (Blender-Achsen) und Hüftposition für Frame fi."""
        fi = int(min(max(fi, 0), self.n - 1)); row = self.data[fi]; c = 0
        R = [None] * len(self.joints); hip = None
        for k, j in enumerate(self.joints):
            ch = j['channels']; local = np.eye(3)
            for name in ch:
                v = row[c]; c += 1
                if name.endswith('position'):
                    if hip is None: hip = np.zeros(3)
                    hip['XYZ'.index(name[0])] = v
                else: local = local @ _rot(name[0], v)
            R[k] = local if j['parent'] is None else R[j['parent']] @ local
        Rb = {j['name']: P @ R[k] @ P.T for k, j in enumerate(self.joints)}
        return Rb, P @ hip


def ik_off(ch):
    pb = ch['arm'].pose.bones
    for holder in ('Properties', 'Properties_IKFK'):
        if holder not in pb: continue
        for k in list(pb[holder].keys()):
            kl = k.lower()
            if kl.startswith('ik_') and not any(x in kl for x in ('stretch', 'pole', 'parent', 'finger', 'follow')):
                v = pb[holder][k]
                if isinstance(v, (int, float)): pb[holder][k] = type(v)(0)


W_DEFAULT = {'Hips': 0.45, 'LowerBack': 0.6, 'Spine': 0.6, 'Spine1': 0.6, 'Neck1': 0.3, 'Head': 0.3,
             'LeftShoulder': 0.5, 'RightShoulder': 0.5, 'LeftArm': 0.7, 'RightArm': 0.7, 'LeftForeArm': 0.75, 'RightForeArm': 0.75,
             'LeftHand': 0.6, 'RightHand': 0.6, 'LeftUpLeg': 0.6, 'RightUpLeg': 0.6, 'LeftLeg': 0.6, 'RightLeg': 0.6, 'LeftFoot': 0.5, 'RightFoot': 0.5}
NEUTRAL = {'LeftArm': (6, 0, -78), 'RightArm': (6, 0, 78)}   # Grundhaltung (Arme hängen), Richtung der Mischung


def set_world(pb, M, w=1.0, neutral=None):
    """Wie pb.matrix = M (Armature-Raum), aber selbst gerechnet (der Setter stürzt bei manchen Rain-Knochen ab)."""
    rest = pb.bone.matrix_local
    base = (pb.parent.matrix @ (pb.parent.bone.matrix_local.inverted() @ rest)) if pb.parent else rest
    loc, rot, _ = (base.inverted() @ M).decompose()
    if w < 1.0:
        rot = (neutral or Quaternion()).slerp(rot, w); loc = loc * w
    pb.location = loc; pb.rotation_quaternion = rot
    pb.rotation_euler = rot.to_euler(pb.rotation_mode if pb.rotation_mode not in ('QUATERNION', 'AXIS_ANGLE') else 'XYZ')


def apply(ch, clip, n, src_start=0.0, fps=24, yaw=0.0, frames=None, speed=1.0, keep_root=True, blend_in=0, align_each=False, weights=None):
    """Clip ab Sekunde src_start auf Figur ch legen, Frames 1..n (oder nur `frames`)."""
    b = BVH(clip_path(clip)); ik_off(ch)
    arm = ch['arm']; pb = arm.pose.bones; k = 0 if ch['kind'] == 'rain' else 1
    tgt = {s: pb.get(MAP[s][k]) for s in MAP}
    tgt = {s: v for s, v in tgt.items() if v is not None}
    rest = {s: arm.data.bones[v.name].matrix_local.copy() for s, v in tgt.items()}
    # Ruhepose-Angleichung: Zielknochen-Richtung → Quell-Richtung (z. B. CMU-Oberschenkel stehen leicht schräg)
    A = {}
    for s_, m in rest.items():
        if s_ in b.rest_dir and s_ not in ('Hips',):
            td = m.to_3x3().col[1].normalized(); sd = Vector(b.rest_dir[s_].tolist())
            A[s_] = td.rotation_difference(sd).to_matrix()
        else:
            A[s_] = Matrix.Identity(3)
    # Ausrichtung: linke Seite der Quelle (bei src_start) → +X der Figur (Figur blickt nach −Y)
    f0 = src_start / b.dt
    R0, h0 = b.pose(f0)
    lv = R0['Hips'] @ np.array([1.0, 0, 0]); yaw0 = math.atan2(lv[1], lv[0])
    C = Matrix.Rotation(-yaw0 + math.radians(yaw), 3, 'Z')
    scale = (arm.data.bones[tgt['Hips'].name].head_local.z) / (b.hip_h + 1e-9)
    Wt = dict(W_DEFAULT, **(weights or {}))
    neut = {s_: Euler([math.radians(v) for v in NEUTRAL[s_]], 'XYZ').to_quaternion() if s_ in NEUTRAL else Quaternion() for s_ in tgt}
    for s in tgt: tgt[s].rotation_mode = 'QUATERNION'
    want = frames if frames is not None else range(1, n + 1)
    for f in sorted(set(want)):
        fi = f0 + (f - 1) / fps * speed / b.dt
        Rw, hp = b.pose(fi)
        if align_each:   # (nur für Übersichten) jede Pose frontal
            lv = Rw['Hips'] @ np.array([1.0, 0, 0]); C = Matrix.Rotation(-math.atan2(lv[1], lv[0]) + math.radians(yaw), 3, 'Z')
        for lev in LEVELS:
            for s in lev:
                if s not in tgt: continue
                Sd = Matrix([list(r) for r in Rw[s]])
                Rt = (C @ Sd @ A[s] @ rest[s].to_3x3()).to_4x4()
                if s == 'Hips':
                    d = Vector(((hp - h0) * scale).tolist()); d = C @ d
                    if not keep_root: d.x = d.y = 0
                    Rt.translation = rest[s].translation + d
                else:
                    Rt.translation = tgt[s].matrix.translation
                set_world(tgt[s], Rt, Wt.get(s, 1.0), neut[s])
            bpy.context.view_layer.update()
        for s in tgt:
            tgt[s].keyframe_insert('rotation_quaternion', frame=f); tgt[s].keyframe_insert('rotation_euler', frame=f)
            if s == 'Hips': tgt[s].keyframe_insert('location', frame=f)
    return tgt
