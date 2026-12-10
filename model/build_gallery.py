"""
德农馆夜间展厅 — Blender 参数化建模
产出 gallery.glb：真正的 3D 网格（墙/门洞/踢脚线/画框/玻璃罩/家具/灯具）
坐标系：与 roam3d.js 一致，X 东、Z 南，房间中心：
  hall(0,0) cctv(-8,0) restore(8,0) office(0,-8) corridor(8,-8) center(0,8) exit(0,16)
Blender 用 Y=-Z（因为 glTF 导出会把 Blender Y 翻成 -Z）→ 这里直接用 Blender (x, y)，导出后 JS 用 (x, -y)。
为了对齐，建模时把房间中心 (x, z) 写成 Blender (x, -z)。
"""
import bpy, math, sys, os
from mathutils import Vector, Matrix

W, D, H = 6.0, 6.0, 3.4
DOOR_W, DOOR_H = 1.8, 2.45
EYE = 1.62

ROOMS = {
    'hall':     (0, 0),
    'cctv':     (-8, 0),
    'restore':  (8, 0),
    'office':   (0, -8),
    'corridor': (8, -8),
    'center':   (0, 8),
    'exit':     (0, 16),
}
LINKS = [
    ('hall','cctv'), ('hall','restore'), ('hall','office'),
    ('hall','center'), ('office','corridor'), ('center','exit')
]

def bpos(x, z):
    """JS (x,z) -> Blender (x, -y)"""
    return (x, -z)

def clear():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)

def mat(name, color, rough=0.8, metal=0.0, emit=None, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if emit:
        # Blender 4.x: 'Emission'; Blender 5.x: 'Emission Color'
        for key in ('Emission Color', 'Emission'):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*emit, 1)
                break
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = 1.4
    if alpha < 1:
        bsdf.inputs['Alpha'].default_value = alpha
        m.blend_method = 'BLEND'
        m.use_nodes = True
    m.diffuse_color = (*color, alpha)
    return m

M = {}
def mats():
    M['floor'] = mat('stone_floor', (0.10,0.095,0.085), .55, .18)
    M['wall']  = mat('wall_plaster', (0.13,0.125,0.115), .95, 0)
    M['ceil']  = mat('ceiling', (0.045,0.05,0.06), 1, 0)
    M['trim']  = mat('gold_trim', (0.42,0.33,0.17), .4, .7)
    M['wood']  = mat('dark_wood', (0.16,0.10,0.06), .8, .05)
    M['metal'] = mat('brushed_metal', (0.32,0.35,0.38), .35, .8)
    M['glass'] = mat('glass', (0.55,0.68,0.78), .08, .05, alpha=.18)
    M['screen']= mat('screen', (0.05,0.10,0.14), .3, .2, emit=(0.05,0.16,0.22))
    M['off']   = mat('screen_off', (0.03,0.035,0.04), .5, 0)
    M['paper'] = mat('paper', (0.6,0.57,0.5), .95, 0)
    M['fabric']= mat('chair_fabric', (0.16,0.13,0.10), .98, 0)
    M['uv']    = mat('uv_lamp', (0.35,0.16,0.75), .4, 0, emit=(0.25,0.08,0.6))
    M['lamp']  = mat('lamp_glow', (1.0,0.82,0.55), .3, 0, emit=(1.0,0.75,0.4))
    M['mona']  = mat('mona_canvas', (0.35,0.26,0.16), .9, 0)
    M['door']  = mat('door', (0.09,0.10,0.115), .7, .15)
    M['figure']= mat('figure_cloth', (0.115,0.118,0.135), .92, 0)
    M['skin']  = mat('figure_skin', (0.56,0.46,0.39), .78, 0)

def cube(name, loc, scale, material, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = o.modifiers.new('bevel', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    o.data.materials.append(material)
    return o

def wall_segment(cx, cz, along, length, material=None):
    if material is None: material = M['wall']
    """沿 X 或 Z 的墙段，带厚度 0.18、高度 H，中心 (cx,cz)"""
    bx, by = bpos(cx, cz)
    if along == 'x':
        o = cube('wall', (bx, by, H/2), (length, 0.18, H), material)
    else:
        o = cube('wall', (bx, by, H/2), (0.18, length, H), material)
    return o

def build_room(key, cx, cz, neighbors):
    bx, by = bpos(cx, cz)
    # 地面 / 天花（带厚度）
    cube(f'{key}_floor', (bx, by, -0.06), (W, D, 0.12), M['floor'])
    cube(f'{key}_ceil',  (bx, by, H+0.06), (W, D, 0.12), M['ceil'])
    # 踢脚线
    for off in (-D/2+0.09, D/2-0.09):
        cube(f'{key}_trim', (bx, by+off, 0.09), (W, 0.05, 0.18), M['trim'])
    for off in (-W/2+0.09, W/2-0.09):
        cube(f'{key}_trim', (bx+off, by, 0.09), (0.05, D, 0.18), M['trim'])

    # 四面墙：north(-Z, by+), south(+Z, by-), west(-X), east(+X)
    # neighbors 里记录哪面有门
    sides = [
        ('n', cx, cz-D/2, 'x', 'z', -1),
        ('s', cx, cz+D/2, 'x', 'z',  1),
        ('w', cx-W/2, cz, 'z', 'x', -1),
        ('e', cx+W/2, cz, 'z', 'x',  1),
    ]
    for side, wx, wz, along, axis, sgn in sides:
        has_door = side in neighbors
        if not has_door:
            wall_segment(wx, wz, along, W if along=='x' else D)
        else:
            # 门洞：左右两段 + 门楣 + 门框
            seg = (W - DOOR_W)/2
            if along == 'x':
                wall_segment(wx - (DOOR_W/2+seg/2), wz, 'x', seg)
                wall_segment(wx + (DOOR_W/2+seg/2), wz, 'x', seg)
                # 门楣
                bx2, by2 = bpos(wx, wz)
                cube(f'{key}_lintel', (bx2, by2, DOOR_H+(H-DOOR_H)/2), (DOOR_W, 0.18, H-DOOR_H), M['wall'])
                # 门框（金色竖边）
                cube(f'{key}_doorframe', (bx2-DOOR_W/2, by2, DOOR_H/2), (0.06, 0.22, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2+DOOR_W/2, by2, DOOR_H/2), (0.06, 0.22, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2, DOOR_H), (DOOR_W, 0.22, 0.06), M['trim'])
            else:
                wall_segment(wx, wz - (DOOR_W/2+seg/2), 'z', seg)
                wall_segment(wx, wz + (DOOR_W/2+seg/2), 'z', seg)
                bx2, by2 = bpos(wx, wz)
                cube(f'{key}_lintel', (bx2, by2, DOOR_H+(H-DOOR_H)/2), (0.18, DOOR_W, H-DOOR_H), M['wall'])
                cube(f'{key}_doorframe', (bx2, by2-DOOR_W/2, DOOR_H/2), (0.22, 0.06, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2+DOOR_W/2, DOOR_H/2), (0.22, 0.06, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2, DOOR_H), (0.22, DOOR_W, 0.06), M['trim'])

def neighbors_of(key):
    d = {'n':set(),'s':set(),'w':set(),'e':set()}
    cx, cz = ROOMS[key]
    for a,b in LINKS:
        other = None
        if a==key: other=b
        elif b==key: other=a
        if other:
            ox, oz = ROOMS[other]
            dx, dz = ox-cx, oz-cz
            if abs(dz)>abs(dx): d['s' if dz>0 else 'n'].add(other)
            else: d['e' if dx>0 else 'w'].add(other)
    return d

# ---------- 家具建模 ----------
def add_mona(cx, cz):
    bx, by = bpos(cx, cz-2.82)
    # 多层画框（带倒角浮雕感）
    cube('mona_frame_out', (bx, by, 1.72), (1.15, 0.09, 1.52), M['trim'], bevel=.02)
    cube('mona_frame_in',  (bx, by, 1.72), (1.02, 0.12, 1.38), M['wood'], bevel=.015)
    cube('mona_canvas',    (bx, by-0.03, 1.72), (0.86, 0.03, 1.16), M['mona'])
    # 玻璃罩：底座 + 4 立柱 + 顶框 + 玻璃面
    gz = cz-2.05
    gbx, gby = bpos(cx, gz)
    cube('glass_base', (gbx, gby, 0.12), (1.45, 0.55, 0.24), M['metal'], bevel=.02)
    for sx in (-0.68,0.68):
        cube('glass_post', (gbx+sx, gby, 1.0), (0.04, 0.5, 1.76), M['metal'])
    cube('glass_top', (gbx, gby, 1.88), (1.4, 0.5, 0.05), M['metal'])
    # 玻璃（四面，透明）
    cube('glass_front', (gbx, gby-0.24, 1.0), (1.36, 0.012, 1.72), M['glass'])
    cube('glass_back',  (gbx, gby+0.24, 1.0), (1.36, 0.012, 1.72), M['glass'])
    cube('glass_side',  (gbx-0.68, gby, 1.0), (0.012, 0.48, 1.72), M['glass'])
    cube('glass_side',  (gbx+0.68, gby, 1.0), (0.012, 0.48, 1.72), M['glass'])
    # 射灯轨道
    rbx, rby = bpos(cx, cz-2.6)
    cube('rail', (rbx, rby, 2.95), (3.4, 0.06, 0.07), M['metal'])
    for k in (-1.1, 0, 1.1):
        cube('rail_head', (rbx+k, rby, 2.84), (0.13, 0.13, 0.2), M['trim'], bevel=.02)

def add_screens(cx, cz):
    bx, by = bpos(cx, cz-2.82)
    cube('monitor_frame', (bx, by, 1.72), (3.1, 0.12, 1.7), M['metal'], bevel=.015)
    for row in range(2):
        for col in range(3):
            sx = bx + (col-1)*1.0
            sy = 1.72 + (0.5 if row==0 else -0.5)
            material = M['off'] if (row==1 and col==1) else M['screen']
            cube('monitor', (sx, by-0.07, sy), (0.92, 0.02, 0.58), material)
    # 值班桌
    tbx, tby = bpos(cx-1.6, cz+0.6)
    cube('desk_top', (tbx, tby, 0.8), (1.9, 0.9, 0.07), M['wood'], bevel=.01)
    for dx in (-0.85,0.85):
        for dy in (-0.38,0.38):
            cube('desk_leg', (tbx+dx, tby+dy, 0.4), (0.07,0.07,0.8), M['wood'])
    cube('duty_log', (tbx+0.4, tby, 0.85), (0.4,0.3,0.02), M['paper'])

def add_lab(cx, cz):
    # 工作台
    bx, by = bpos(cx+1.0, cz+0.4)
    cube('lab_top', (bx, by, 0.92), (2.3, 1.0, 0.09), M['metal'], bevel=.01)
    for dx in (-1.0,1.0):
        cube('lab_leg', (bx+dx, by, 0.45), (0.08,0.9,0.9), M['metal'])
    # UV 灯
    ux, uy = bpos(cx-1.2, cz-2.65)
    cube('uv_body', (ux, uy, 1.9), (0.34,0.2,0.16), M['metal'], bevel=.02)
    cube('uv_tube', (ux, uy-0.05, 1.83), (0.3,0.06,0.05), M['uv'])
    # 工具（刮刀缺口：只放刷子+树脂瓶）
    cube('brush', (bx-0.6, by, 0.99), (0.25,0.03,0.02), M['wood'])
    cube('resin', (bx-0.2, by, 1.02), (0.09,0.09,0.18), M['glass'])

def add_office(cx, cz):
    bx, by = bpos(cx, cz-1.5)
    cube('desk_top', (bx, by, 0.82), (2.0,0.95,0.08), M['wood'], bevel=.01)
    for dx in (-0.9,0.9):
        for dy in (-0.4,0.4):
            cube('desk_leg', (bx+dx, by+dy, 0.41), (0.08,0.08,0.82), M['wood'])
    # 档案柜
    ax, ay = bpos(cx-2.2, cz-2.1)
    cube('cabinet', (ax, ay, 0.95), (1.0,0.55,1.9), M['wood'], bevel=.015)
    for d in range(3):
        cube('drawer_line', (ax, ay-0.28, 0.4+d*0.55), (0.85,0.02,0.02), M['trim'])
    cube('letter', (bx+0.45, by, 0.87), (0.42,0.3,0.02), M['paper'])
    # 椅子
    add_chair(cx, cz-0.4, 0)

def add_chair(cx, cz, ry=0):
    bx, by = bpos(cx, cz)
    cube('chair_seat', (bx, by, 0.47), (0.46,0.46,0.06), M['fabric'], bevel=.02)
    cube('chair_back', (bx, by-0.2, 0.78), (0.46,0.06,0.6), M['fabric'], bevel=.02)
    for dx in (-0.19,0.19):
        for dy in (-0.19,0.19):
            cube('chair_leg', (bx+dx, by+dy, 0.23), (0.05,0.05,0.46), M['wood'])

def add_center(cx, cz):
    seats = [(-1.9,-1.5,.3), (0,-1.5,0), (1.9,-1.5,-.3),
             (-1.9,1.5,2.8), (0,1.5,3.14), (1.9,1.5,-2.8)]
    for sx,sz,ry in seats:
        add_chair(cx+sx, cz+sz, ry)
    # 中央吊灯
    bx, by = bpos(cx, cz)
    cube('lamp_rod', (bx, by, H-0.25), (0.03,0.03,0.5), M['metal'])
    cube('lamp_shade', (bx, by, H-0.55), (0.5,0.5,0.28), M['trim'], bevel=.03)
    cube('lamp_bulb', (bx, by, H-0.72), (0.3,0.3,0.08), M['lamp'])

def add_exit(cx, cz):
    bx, by = bpos(cx, cz-2.4)
    cube('sign_board', (bx, by, 1.15), (1.2,0.05,0.7), M['paper'], bevel=.01)
    tbx, tby = bpos(cx, cz-1.4)
    cube('sign_desk', (tbx, tby, 0.85), (1.6,0.8,0.07), M['wood'], bevel=.01)
    for dx in (-0.7,0.7):
        cube('sign_leg', (tbx+dx, tby, 0.42), (0.07,0.07,0.84), M['wood'])
    cube('sign_pen', (tbx+0.4, tby-0.1, 0.9), (0.02,0.22,0.02), M['metal'])

def add_corridor(cx, cz):
    bx, by = bpos(cx, cz-2.85)
    cube('corridor_door', (bx, by, 1.22), (1.55,0.1,2.44), M['door'], bevel=.01)
    cube('corridor_knob', (bx+0.55, by-0.08, 1.2), (0.06,0.06,0.06), M['trim'])
    # 摄像头（盲区暗示）
    cube('camera', (bpos(cx+2.35, cz-2.6)[0], bpos(cx+2.35, cz-2.6)[1], 2.75), (0.2,0.3,0.14), M['metal'])

# ---------- 角色人形（空间叙事：走近才开口） ----------
def add_figure(key, cx, cz, yaw=0.0):
    """低多边形人形：腿/躯干/肩/双臂/颈/头，站在房间里。"""
    bx, by = bpos(cx, cz)
    body = M['figure']
    parts = []
    for dx in (-0.11, 0.11):
        parts.append(cube('fig_leg', (bx+dx, by, 0.42), (0.13, 0.15, 0.84), body, bevel=.02))
    parts.append(cube('fig_torso', (bx, by, 1.16), (0.42, 0.24, 0.62), body, bevel=.04))
    parts.append(cube('fig_shoulder', (bx, by, 1.42), (0.50, 0.26, 0.12), body, bevel=.03))
    for dx in (-0.25, 0.25):
        parts.append(cube('fig_arm', (bx+dx, by, 1.12), (0.11, 0.13, 0.60), body, bevel=.02))
    parts.append(cube('fig_neck', (bx, by, 1.50), (0.10, 0.10, 0.08), body))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.13, location=(bx, by, 1.64))
    head = bpy.context.object; head.name='fig_head'
    head.data.materials.append(M['skin'])
    allp = parts + [head]
    for o in allp:
        o.name = f'figure_{key}_{o.name}'
        o.rotation_euler = (0, 0, yaw)
    # 空父物件，便于 JS 整体定位/高亮
    empty = bpy.data.objects.new(f'figure_{key}', None)
    bpy.context.collection.objects.link(empty)
    empty.location = (bx, by, 0)
    empty.rotation_euler = (0, 0, yaw)
    # 挂父级时必须保持世界变换不变。直接赋 o.parent 不会自动计算父级逆矩阵，
    # 部件会把自己已有的世界坐标再叠加一次（位置加两遍、朝向转两遍），
    # 结果四个人形都飘到展厅之外。显式写入父级逆矩阵后，子节点导出为相对父级的偏移。
    empty_mw = Matrix.Translation((bx, by, 0)) @ Matrix.Rotation(yaw, 4, 'Z')
    for o in allp:
        o.parent = empty
        o.matrix_parent_inverse = empty_mw.inverted()
    return empty

def add_figures():
    add_figure('ilya',   1.7,  -1.15, math.radians(18))
    add_figure('marcus', -9.2, -1.50, math.radians(-12))
    add_figure('ada',     8.9,  0.20, math.radians(-150))
    add_figure('henry',   0.6, -9.40, math.radians(170))

def export_glb(path):
    # 只导出 mesh，不导出相机/灯光（光照在 JS 端做，随阶段联动）
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        use_selection=False,
        export_apply=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_materials='EXPORT',
    )
    print('EXPORTED', path, os.path.getsize(path))

def main():
    out = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'gallery.glb'
    clear(); mats()
    for key,(cx,cz) in ROOMS.items():
        build_room(key, cx, cz, neighbors_of(key))
    add_mona(*ROOMS['hall'])
    add_screens(*ROOMS['cctv'])
    add_lab(*ROOMS['restore'])
    add_office(*ROOMS['office'])
    add_center(*ROOMS['center'])
    add_exit(*ROOMS['exit'])
    add_corridor(*ROOMS['corridor'])
    add_figures()
    export_glb(out)
    # 统计
    tris = sum(len(o.data.polygons)*2 for o in bpy.context.scene.objects if o.type=='MESH')
    print('MESH_OBJECTS', len([o for o in bpy.context.scene.objects if o.type=='MESH']))
    print('TRIANGLES_APPROX', tris)

if __name__ == '__main__':
    main()
