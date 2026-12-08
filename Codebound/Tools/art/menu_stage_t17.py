# Codebound main-menu stage from the T17 factory (C:\Users\carlos\Codebound_3D\Codebound_Environment.blend).
# Run inside Blender 5.x with that file open:
#   exec(open(r"C:\Users\carlos\Desktop\Jogo_CODEFACT\Codebound\Tools\art\menu_stage_t17.py", encoding="utf-8").read()); export_stage()
# Writes Resources/MenuStage/menu_factory.fbx + menu_materials.json in the same contract as menu_stage.py
# (Mark_* camera / screen / belt markers, LampLight_* spots, Proto_Item_*, Trolley + Mark_Crane_A/B), so MenuStage and
# MenuFactory load it unchanged. Nothing in the environment is modified: everything is built in a temporary scene that
# is deleted afterwards (the .blend is not saved).
import bpy, json, math, os
import numpy as np
from mathutils import Matrix, Vector

SRC = "CB_Environment"
OUT = r"C:\Users\carlos\Desktop\Jogo_CODEFACT\Codebound\Assets\Codebound\Resources\MenuStage"
EYE, LOOK = Vector((-17.0, -34.0, 8.0)), Vector((-4.0, -19.0, 0.0))   # high view from the west over the dock cell: arms, docks and the supply line on the right half (the menu panel covers the left); lens 24 mm -> vertical FOV ~46 deg
WS_AT = Matrix.Translation((-4.5, -22.0, 0.0)) @ Matrix.Rotation(math.radians(-45), 4, "Z")   # the workstation, beside the supply line, facing the camera
BELTS = {   # belt runs whose rubber becomes BeltSurface_<name> (the game scrolls it): run -> (belt, A, B) as the Mark_Belt_* ends
    "CB_CONV_RUN_SUPPLY_01": ("Front", (-8.0, -28.4), (-8.0, -15.0)), "CB_CONV_RUN_SUPPLY_02": ("Incline", (-8.0, -15.0), (-8.0, -4.0)),
    "CB_CONV_RUN_SUPPLY_03": ("High", (-8.0, -4.0), (-8.0, 12.4)), "CB_CONV_RUN_DOCK1_01": ("DockA", (-12.0, -35.6), (-12.0, -28.0)),
    "CB_CONV_RUN_DOCK2_01": ("DockB", (-4.0, -35.6), (-4.0, -28.0)),
}
# objects the menu leaves out (user): the supply hopper and the two robot controller cabinets by the docks
MENU_HIDE = {"CB_CONV_FEEDER_SUPPLY", "CB_ELEC_ROBOT_CONTROLLER_005", "CB_ELEC_ROBOT_CONTROLLER_006"}
ARMS = {"CB_ROB_ARM_A_005": "DockA", "CB_ROB_ARM_A_006": "DockB"}   # arm -> the dock belt it unloads onto the supply line
RADIUS = 72.0          # geometry further than this from the camera is not exported
MAX_LAMPS = 26         # high-bay fixtures turned into Unity spots (nearest first)


def _region(M, ob):
    fwd = (LOOK - EYE).normalized()
    pts = [M @ Vector(c) for c in ob.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    near = Vector([min(max(EYE[i], lo[i]), hi[i]) for i in range(3)])
    if (near - EYE).length > RADIUS: return False
    return any((p - EYE).dot(fwd) > -4.0 for p in pts)   # not entirely behind the camera


def _trace_color(sock, default):
    """The colour a weathered material starts from: the RGB feeding the weathering group, else the socket value."""
    if not sock.is_linked: return tuple(sock.default_value)[:3] if hasattr(sock.default_value, "__len__") else default
    n = sock.links[0].from_node
    if n.type == "GROUP" and "Base Color" in n.inputs: return _trace_color(n.inputs["Base Color"], default)
    # procedural colour (noise mixing a base and an alternate colour, ramps): average the colours upstream
    found, seen, todo = [], set(), [(n, 0)]
    while todo:
        n, d = todo.pop()
        if n.name in seen or d > 6: continue
        seen.add(n.name)
        if n.type == "RGB": found.append(tuple(n.outputs[0].default_value)[:3]); continue
        if n.type == "VALTORGB": found += [tuple(e.color)[:3] for e in n.color_ramp.elements]; continue
        for s in n.inputs:
            if s.type != "RGBA" or not s.enabled: continue
            if s.is_linked: todo.append((s.links[0].from_node, d + 1))
            else: found.append(tuple(s.default_value)[:3])
    if not found: return default
    return tuple(sum(c[i] for c in found) / len(found) for i in range(3))


def _value(sock, group_name, default):
    if not sock.is_linked: return float(sock.default_value)
    n = sock.links[0].from_node
    if n.type == "GROUP" and group_name in n.inputs: return _value(n.inputs[group_name], group_name, default)
    if n.type == "VALUE": return float(n.outputs[0].default_value)
    if n.type == "MATH":   # base value +/- a noise term: the first plain number is the base
        for s in n.inputs:
            if s.enabled and not s.is_linked: return float(s.default_value)
        return _value(n.inputs[0], group_name, default)
    return default


def material_table(mats):
    t = {}
    for m in mats:
        if m is None or not m.use_nodes: continue
        p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if p is None: continue
        col = _trace_color(p.inputs["Base Color"], (0.5, 0.5, 0.5))
        metal = _value(p.inputs["Metallic"], "Base Metallic", 0.0)
        rough = _value(p.inputs["Roughness"], "Base Roughness", 0.5)
        ecol = _trace_color(p.inputs["Emission Color"], (0, 0, 0))
        es = float(p.inputs["Emission Strength"].default_value) if not p.inputs["Emission Strength"].is_linked else 1.0
        alpha = float(p.inputs["Alpha"].default_value) if not p.inputs["Alpha"].is_linked else 0.35
        t[m.name] = {"color": [round(c, 4) for c in col], "metal": round(metal, 3), "smooth": round(1 - rough, 3),
                     "emit": [round(c * es, 4) for c in ecol], "alpha": round(alpha, 3)}
    return t


def _box_uv(me):
    """World-space box projection (1 UV unit = 1 m): the game's grime texture tiles at a real scale."""
    n = len(me.polygons)
    if n == 0: return
    nrm = np.empty(n * 3); me.polygons.foreach_get("normal", nrm); nrm = nrm.reshape(-1, 3)
    ls = np.empty(n, dtype=np.int64); me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(n, dtype=np.int64); me.polygons.foreach_get("loop_total", lt)
    loop_poly = np.empty(len(me.loops), dtype=np.int64)
    for s, c, i in zip(ls, lt, range(n)): loop_poly[s:s + c] = i   # shortcut: python loop over faces, ~1 s per 500k
    lv = np.empty(len(me.loops), dtype=np.int64); me.loops.foreach_get("vertex_index", lv)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    p = co[lv]; ax = np.abs(nrm[loop_poly]).argmax(1)
    u = np.where(ax == 0, p[:, 1], p[:, 0]); v = np.where(ax == 2, p[:, 1], p[:, 2])
    uv = me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.stack([u, v], 1).ravel())


FLOOR = {"mat": "CB_MAT_CONCRETE_FLOOR_001", "x0": -26.0, "y0": -40.0, "size": 32.0, "px": 2048}   # floor area the overview sees


def bake_floor():
    """Bake the slab's weathered colour (oil, cracks, grime, wall dust) for the camera's floor area into
    Resources/MenuStage/menu_floor.png. A temporary plane takes the slab's colour by selected-to-active, lighting excluded;
    the game maps it with the world-space box UVs (u = x, v = y in metres) through menu_materials.json."""
    src = bpy.data.scenes[SRC]; win = bpy.context.window; win.scene = src
    vl = bpy.context.view_layer
    slab = bpy.data.objects["CB_ENV_SLAB_MAIN_001"]
    x0, y0, size, px = FLOOR["x0"], FLOOR["y0"], FLOOR["size"], FLOOR["px"]
    img = bpy.data.images.new("CB_TMP_FLOOR_BAKE", px, px, alpha=False)
    me = bpy.data.meshes.new("CB_TMP_FLOOR_PLANE")
    me.from_pydata([(x0, y0, 0.02), (x0 + size, y0, 0.02), (x0 + size, y0 + size, 0.02), (x0, y0 + size, 0.02)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]): uv.data[i].uv = c
    mat = bpy.data.materials.new("CB_TMP_FLOOR_BAKE"); mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage"); node.image = img; mat.node_tree.nodes.active = node
    me.materials.append(mat)
    plane = bpy.data.objects.new("CB_TMP_FLOOR_PLANE", me); src.collection.objects.link(plane)
    old_sel = [o for o in vl.objects if o.select_get()]; old_active = vl.objects.active
    r = src.render; old = (r.engine, src.cycles.samples, r.bake.use_selected_to_active, r.bake.cage_extrusion, r.bake.max_ray_distance)
    try:
        r.engine = "CYCLES"; src.cycles.samples = 16
        r.bake.use_selected_to_active = True; r.bake.cage_extrusion = 0.05; r.bake.max_ray_distance = 0.2
        for o in old_sel: o.select_set(False)
        slab.select_set(True); plane.select_set(True); vl.objects.active = plane
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=4)
        path = os.path.join(OUT, "menu_floor.png")
        img.filepath_raw = path; img.file_format = "PNG"; img.save()
        print("floor baked:", path)
        return path
    finally:
        r.engine, src.cycles.samples, r.bake.use_selected_to_active, r.bake.cage_extrusion, r.bake.max_ray_distance = old
        bpy.data.objects.remove(plane); bpy.data.meshes.remove(me); bpy.data.materials.remove(mat); bpy.data.images.remove(img)
        for o in old_sel:
            if o.name in vl.objects: o.select_set(True)
        vl.objects.active = old_active


def _upstream_image(sock, depth=0):
    """First image texture feeding a socket (through normal-map, mix and group-free nodes)."""
    if sock is None or not sock.is_linked or depth > 6: return None
    n = sock.links[0].from_node
    if n.type == "TEX_IMAGE": return n.image
    for s in n.inputs:
        img = _upstream_image(s, depth + 1)
        if img is not None: return img
    return None


def export_textures(table, mats):
    """The Poly Haven maps the T19 pass layered into a material (colour + normal) go to Resources/MenuStage/tex at 1K,
    with the tile size and the colour mean, so the game can show the same surfaces. Materials with a baked texture
    (the floor) keep their bake."""
    os.makedirs(os.path.join(OUT, "tex"), exist_ok=True)
    done = {}
    for m in mats:
        if m is None or m.name not in table or "tex" in table[m.name] or not m.use_nodes: continue
        if m.get("cb_asset"):   # downloaded model (swap_assets.py): its own UV maps, white tint, 1 UV unit = 1 texture
            p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            entry = {"tile": 1.0, "mean": 1.0}
            for kind, sock in (("albedo", p and p.inputs["Base Color"]), ("normal", p and p.inputs["Normal"])):
                img = _upstream_image(sock)
                if img is None: continue
                key = "ast_" + bpy.path.clean_name(img.filepath or img.name).lower()[-60:]   # packs reuse file names (base_color.png): the path keeps them apart
                if key not in done:
                    c = img.copy(); c.scale(1024, 1024)
                    c.filepath_raw = os.path.join(OUT, "tex", key + ".jpg"); c.file_format = "JPEG"
                    c.save(); bpy.data.images.remove(c)
                    done[key] = "tex/" + key
                entry[kind] = done[key]
            if "albedo" in entry: table[m.name].update(entry); table[m.name]["color"] = [1.0, 1.0, 1.0]
            continue
        nodes = [n for n in m.node_tree.nodes if n.label == "T19"]
        imgs = [n for n in nodes if n.type == "TEX_IMAGE" and n.image]
        mp = next((n for n in nodes if n.type == "MAPPING"), None)
        sc_ = next((n for n in nodes if n.type == "VECT_MATH" and n.operation == "SCALE"), None)
        nm = next((n for n in nodes if n.type == "NORMAL_MAP"), None)
        if not imgs or mp is None: continue
        entry = {"tile": round(1.0 / mp.inputs["Scale"].default_value[0], 3)}
        if sc_ is not None: entry["mean"] = round(1.0 / sc_.inputs["Scale"].default_value, 4)
        if nm is not None: entry["nstr"] = round(nm.inputs["Strength"].default_value, 3)
        for n in imgs:
            kind = "normal" if "nor" in n.image.name.lower() else "albedo" if "diffuse" in n.image.name.lower() else None
            if kind is None: continue
            key = n.image.name.split(".")[0]
            if key not in done:
                c = n.image.copy(); c.scale(1024, 1024)
                c.filepath_raw = os.path.join(OUT, "tex", key + ".jpg"); c.file_format = "JPEG"
                c.save(); bpy.data.images.remove(c)
                done[key] = "tex/" + key
            entry[kind] = done[key]
        table[m.name].update(entry)
    return done


# Flat materials that borrow one of the real surface sets already in tex/ (T19). Each keeps its own colour, metal and
# smoothness: Apply() tints the texture by colour / mean. name -> (family, tile in metres, normal strength).
FAMILY = {}
for _n in ("STEEL_001", "SCRATCHED_STEEL", "GREASY_METAL", "METAL_OXIDIZED_001", "RUST_LIGHT", "GRATING_001", "LOUVRE_DARK_001",
           "PORT_BLACK_001", "DOOR_SECTIONAL_001", "SWITCHGEAR_GREY_001", "TRANSFORMER_GREY_001", "PIPE_AIR_BLUE_001", "PIPE_FIRE_RED_001",
           "PIPE_WATER_GREEN_001", "PIPE_INSULATED_001", "ROBOT_PAINT_001", "TANK_WHITE_001", "CONTAINER_GREY_001", "CONTAINER_ORANGE_001",
           "PAINT_ORANGE_001", "PAINT_YELLOW_001", "PAINT_TRUCK_ORANGE_001", "PAINT_CAR_BLACK_001", "PAINT_CAR_BLUE_001", "PAINT_CAR_RED_001",
           "PAINT_CAR_SILVER_001", "PAINT_CAR_WHITE_001"): FAMILY["CB_MAT_" + _n] = ("plate", 2.0, 0.3)
for _n in ("WS_FRAME_DARK", "WS_PAINT_GRAPHITE", "WS_PAINT_ORANGE", "WS_PAINT_YELLOW"): FAMILY["CB_MAT_" + _n] = ("plate", 1.0, 0.3)   # workstation: small panels
for _n in ("ASPHALT_001", "GROUND_GRAVEL_001", "ROCK_001", "FLOOR_PAINT_BLUE_001", "FLOOR_PAINT_GREEN_001", "FLOOR_PAINT_WHITE_001"): FAMILY["CB_MAT_" + _n] = ("concrete", 2.0, 0.5)
for _n in ("RUBBER_001", "WORN_RUBBER", "CABLE_BLACK_001"): FAMILY["CB_MAT_" + _n] = ("rubber", 0.5, 0.25)   # rubberized_track (Poly Haven, CC0)
FAMILY["CB_MAT_TOTE_BLUE_001"] = ("rubber", 0.4, 0.15)   # moulded plastic
for _n in ("PAINT_ORANGE_001", "PAINT_YELLOW_001", "PAINT_TRUCK_ORANGE_001", "PAINT_CAR_BLACK_001", "PAINT_CAR_BLUE_001", "PAINT_CAR_RED_001",
           "PAINT_CAR_SILVER_001", "PAINT_CAR_WHITE_001", "ROBOT_PAINT_001", "TANK_WHITE_001", "CONTAINER_GREY_001", "CONTAINER_ORANGE_001",
           "WS_PAINT_GRAPHITE", "WS_PAINT_ORANGE", "WS_PAINT_YELLOW"): FAMILY["CB_MAT_" + _n] = ("paint", 1.5, 0.35)   # painted_metal_shutter (Poly Haven, CC0)
# families: donor texture set (its own mean) and a neutral, brighter copy for light paints (mean 0.7, the tint reaches 1.0)
# family -> (albedo file, normal file); neutral copies are built from the albedo
DONOR = {"plate": ("metal_plate_02_Diffuse", "metal_plate_02_nor_gl"), "concrete": ("hangar_concrete_floor_Diffuse", "hangar_concrete_floor_nor_gl"),
         "rubber": ("rubberized_track_diff_2k", "rubberized_track_nor_gl_2k"), "paint": ("painted_metal_shutter_diff_2k", "painted_metal_shutter_nor_gl_2k")}


def _neutral(donor):
    """tex/neutral_<donor>.jpg: the donor's grey structure at mean 0.7, so bright paints keep their colour (Apply clamps colour/mean at 1.5)."""
    path = os.path.join(OUT, "tex", "neutral_%s.jpg" % donor)
    img = bpy.data.images.load(os.path.join(OUT, "tex", donor + ".jpg"))
    a = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]; w, h = img.size; bpy.data.images.remove(img)
    g = a.mean(1); g = np.clip(g / g.mean() * 0.7, 0, 1)
    out = bpy.data.images.new("CB_TMP_NEUTRAL", w, h, alpha=False)
    out.pixels.foreach_set(np.stack([g, g, g, np.ones_like(g)], 1).ravel()); out.filepath_raw = path; out.file_format = "JPEG"; out.save()
    mean = float(g.mean()); bpy.data.images.remove(out)
    return "tex/neutral_%s" % donor, mean


def _mean(donor):
    img = bpy.data.images.load(os.path.join(OUT, "tex", donor + ".jpg"))
    m = float(np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3].mean()); bpy.data.images.remove(img)
    return m


def apply_families(table):
    """Gives the flat materials of FAMILY a real texture. Never touches emissive, transparent, baked, belt or downloaded (CB_AST_) ones."""
    neutral = {k: _neutral(v[0]) for k, v in DONOR.items()}
    DONOR_MEAN = {k: _mean(v[0]) for k, v in DONOR.items()}
    out = {"plate": [], "concrete": [], "rubber": [], "paint": [], "neutral": []}; bad = []
    for name, (fam, tile, nstr) in FAMILY.items():
        e = table.get(name)
        if e is None: continue   # not in this export
        if "albedo" in e or "tex" in e or e["alpha"] < 0.99 or max(e["emit"]) > 0: bad.append(name); continue
        dmean = DONOR_MEAN[fam]
        if max(e["color"]) / dmean <= 1.5: albedo, mean = "tex/" + DONOR[fam][0], dmean; out[fam].append(name)
        else: (albedo, mean) = neutral[fam]; out["neutral"].append(name)
        e.update({"albedo": albedo, "normal": "tex/" + DONOR[fam][1], "tile": tile, "mean": round(mean, 4), "nstr": nstr})
    blue, floor = table.get("CB_MAT_FLOOR_PAINT_BLUE_001"), table.get("CB_MAT_CONCRETE_FLOOR_001")
    if blue and floor: blue.clear(); blue.update(floor)   # the blue dock-cell paint reads as a hard colour patch in the menu: same material (baked floor texture included) as the concrete around it
    print("families:", {k: len(v) for k, v in out.items()}, "| skipped (already textured, baked, emissive or transparent):", bad)
    return out



def split_belt(me, belt, a, b):
    """Moves the upward faces of the belt rubber into their own object BeltSurface_<belt>, with u running 0..1 from the
    belt's A end to its B end and v across it: MenuFactory scrolls that texture at the belt's speed."""
    import bmesh
    idx = {i for i, m in enumerate(me.materials) if m and m.name == "CB_MAT_BELT_RUBBER_001"}
    if not idx: return None
    bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    top = [f for f in bm.faces if f.material_index in idx and f.normal.z > 0.5]
    if not top: bm.free(); return None
    a2, b2 = Vector(a), Vector(b); d = b2 - a2; L = d.length; d /= L; side = Vector((-d.y, d.x))
    sb = bmesh.new()
    vmap = {}
    uv = sb.loops.layers.uv.new("UVMap")
    for f in top:
        vs = []
        for v in f.verts:
            if v not in vmap: vmap[v] = sb.verts.new(v.co)
            vs.append(vmap[v])
        nf = sb.faces.new(vs); nf.material_index = f.material_index
        for loop in nf.loops:
            q = Vector((loop.vert.co.x, loop.vert.co.y)) - a2
            loop[uv].uv = (q.dot(d) / L, q.dot(side) + 0.5)
    sme = bpy.data.meshes.new("BeltSurface_" + belt); sb.to_mesh(sme); sb.free()
    for m in me.materials: sme.materials.append(m)
    bmesh.ops.delete(bm, geom=top, context="FACES"); bm.to_mesh(me); bm.free()
    return bpy.data.objects.new("BeltSurface_" + belt, sme)


def export_stage():
    src = bpy.data.scenes[SRC]
    win = bpy.context.window
    old_scene = win.scene
    win.scene = src
    dg = bpy.context.evaluated_depsgraph_get()
    exp = bpy.data.scenes.new("CB_MenuExport_TMP")
    made_meshes, made_mats, made_lights = [], [], []
    try:
        coll = exp.collection
        screen_mat = bpy.data.materials.new("ScreenBg"); made_mats.append(screen_mat)
        statics, trolley, mats, shuttles, rig, tote_mesh = [], None, set(), {}, {}, None
        ws = bpy.data.objects["CB_WS_INSTANCE_001"]
        ws_move = WS_AT @ ws.matrix_world.inverted()   # the menu's copy of the workstation stands facing the camera
        for inst in dg.object_instances:
            ob = inst.object
            if ob.type not in {"MESH", "CURVE", "FONT"}: continue
            M = inst.matrix_world.copy()
            if inst.is_instance and inst.parent and inst.parent.original == ws: M = ws_move @ M
            if not _region(M, ob): continue
            if ob.original.name.startswith("CB_CONV_ITEM_TOTE_"): continue   # the game moves its own items: no frozen copies
            if ob.original.name.startswith(("CB_ROB_AGV_A_", "CB_PROP_FORKLIFT_")): continue   # no vehicles in the menu (user)
            if ob.original.name in MENU_HIDE or (inst.parent and inst.parent.original.name in MENU_HIDE): continue   # kept in Blender, left out of the menu (user)
            me = bpy.data.meshes.new_from_object(ob, preserve_all_data_layers=False, depsgraph=dg)
            drop = {i for i, m in enumerate(me.materials) if m and m.name == "CB_MAT_DECAL_GRIME_001"}
            if drop:   # grime decals are soft procedural blobs in Blender; as flat 35% quads they show up as dark hard-edged rectangles on the floor
                import bmesh
                bm = bmesh.new(); bm.from_mesh(me)
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context="FACES")
                bm.to_mesh(me); bm.free()
            if len(me.polygons) == 0: bpy.data.meshes.remove(me); continue
            made_meshes.append(me)
            name = ob.original.name
            if name == "CB_WS_SCREEN_001": me.materials.clear(); me.materials.append(screen_mat)
            for m in me.materials: mats.add(m)
            if name == "CB_DENS_CRANE_001" and not inst.is_instance:   # the travelling crane keeps its own pivot
                o = bpy.data.objects.new("Trolley", me); o.matrix_world = M; coll.objects.link(o); trolley = o; continue
            part = next((k for k in ARMS if name.startswith(k + "_") and not name.endswith("_BASE")), None)
            if part and name.endswith("_TOTE"): continue   # the arm carries the belt's own tote in the game
            if part and not inst.is_instance:   # animated arm: joints keep their pivots, parented like in Blender
                o = bpy.data.objects.new("RobArm_%s_%s" % (ARMS[part], name.rsplit("_", 1)[1].title()), me); coll.objects.link(o)
                rig[name] = (o, M, ob.original.parent.name if ob.original.parent else None)
                if name.endswith("_TOTE") and tote_mesh is None: tote_mesh = me.copy(); made_meshes.append(tote_mesh); tote_mesh.transform(M)
                continue
            me.transform(M)
            if name in BELTS and not inst.is_instance:
                surf = split_belt(me, *BELTS[name])
                if surf is not None:
                    made_meshes.append(surf.data); coll.objects.link(surf)
            if name.startswith("CB_ROB_AGV_A_00") or name == "CB_PROP_FORKLIFT_001":   # vehicles drive in the game: one object each
                o = bpy.data.objects.new(name, me); coll.objects.link(o); shuttles.setdefault("Fork" if "FORK" in name else name[:len("CB_ROB_AGV_A_00") + 1][-1], []).append(o); continue
            o = bpy.data.objects.new(name, me); coll.objects.link(o); statics.append(o)

        # merge the static geometry per material (few draw calls), then box UVs in world space
        win.scene = exp
        for o in exp.objects: o.select_set(False)
        for o in statics: o.select_set(True)
        bpy.context.view_layer.objects.active = statics[0]
        bpy.ops.object.join()
        big = bpy.context.view_layer.objects.active; big.name = "Static"
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.separate(type="MATERIAL"); bpy.ops.object.mode_set(mode="OBJECT")
        tris = 0
        for o in [o for o in exp.objects if o.type == "MESH" and o.name.startswith("Static")]:
            if o.data.materials and o.data.materials[0]: o.name = "Static_" + o.data.materials[0].name
            if not (o.data.materials and o.data.materials[0] and o.data.materials[0].get("cb_asset")): _box_uv(o.data)   # downloaded models keep their UVs
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
            if o.data not in made_meshes: made_meshes.append(o.data)
        if trolley: _box_uv(trolley.data)
        for k, parts in shuttles.items():   # Shuttle_<n>: origin on the floor at the AGV centre
            for o in exp.objects: o.select_set(False)
            for o in parts: o.select_set(True)
            bpy.context.view_layer.objects.active = parts[0]
            if len(parts) > 1: bpy.ops.object.join()
            o = bpy.context.view_layer.objects.active; o.name = "Shuttle_" + k
            lo = Vector([min(v.co[i] for v in o.data.vertices) for i in range(3)]); hi = Vector([max(v.co[i] for v in o.data.vertices) for i in range(3)])
            c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
            o.data.transform(__import__("mathutils").Matrix.Translation(-c)); o.location = c
            _box_uv(o.data)
            if o.data not in made_meshes: made_meshes.append(o.data)

        for k in ARMS:   # gripper markers (tip, open pose of each linkage piece) ride along as empties
            for ob in bpy.data.objects:
                if ob.type == "EMPTY" and ob.name.startswith(k + "_") and ob.name in src.objects:
                    o = bpy.data.objects.new("RobArm_%s_%s" % (ARMS[k], ob.name.rsplit("_", 1)[1].title()), None); coll.objects.link(o)
                    rig[ob.name] = (o, ob.matrix_world.copy(), ob.parent.name if ob.parent else None)
        for name, (o, M, parent) in rig.items():   # world pose as basis, then parent with an inverse that keeps it
            o.matrix_basis = M
        for name, (o, M, parent) in rig.items():
            if parent in rig: o.parent = rig[parent][0]; o.matrix_parent_inverse = rig[parent][1].inverted()
            if o.data and not (o.data.materials and o.data.materials[0] and o.data.materials[0].get("cb_asset")): _box_uv(o.data)

        def empty(name, loc):
            e = bpy.data.objects.new(name, None); e.location = loc; coll.objects.link(e); return e

        # markers: camera, terminal glass (the workstation screen, facing the operator at -Y), belts, crane span
        empty("Mark_Cam_Overview", EYE); empty("Mark_Cam_Overview_Look", LOOK)
        s = bpy.data.objects["CB_WS_SCREEN_001"]
        lo = Vector([min(c[i] for c in s.bound_box) for i in range(3)]); hi = Vector([max(c[i] for c in s.bound_box) for i in range(3)])
        Ms = WS_AT @ s.matrix_world   # screen corners in the asset frame (operator at -Y), then where the menu puts it
        for n, (x, z) in (("TL", (lo.x, hi.z)), ("TR", (hi.x, hi.z)), ("BR", (hi.x, lo.z)), ("BL", (lo.x, lo.z))):
            empty("Mark_Screen_" + n, Ms @ Vector((x, lo.y - 0.002, z)))
        X = -8.0   # supply line centre; belt tops measured by ray casts (0.95 m floor run, incline to 4.9 m, elevated run)
        for n, a, b in (("Front", (X, -28.4, 0.95), (X, -15.0, 0.95)), ("Incline", (X, -15.0, 0.98), (X, -4.0, 4.9)), ("High", (X, -4.0, 4.9), (X, 12.4, 4.9))):
            empty("Mark_Belt_%s_A" % n, a); empty("Mark_Belt_%s_B" % n, b)
        for n, x in (("DockA", -12.0), ("DockB", -4.0)):   # the dock belts feed the two arms (top 0.944 m)
            empty("Mark_Belt_%s_A" % n, (x, -36.6, 0.944)); empty("Mark_Belt_%s_B" % n, (x, -28.0, 0.944))   # A inside the dock wall: new totes slide out of it
        if trolley:
            c = trolley.matrix_world.translation
            empty("Mark_Crane_A", c + Vector((-7, 0, 0))); empty("Mark_Crane_B", c + Vector((7, 0, 0)))

        # lights: nearest high bays as LampLight spots (MenuStage tunes them and adds the haze cones), beacons, furnace glow
        bays = sorted((o for o in src.objects if o.type == "LIGHT" and "HIGHBAY" in o.name and o.name.endswith("_L")),
                      key=lambda o: (o.matrix_world.translation - EYE).length)[:MAX_LAMPS]
        def light(name, kind, loc):
            ld = bpy.data.lights.new(name, kind); made_lights.append(ld)
            lo = bpy.data.objects.new(name, ld); lo.location = loc; coll.objects.link(lo); return lo
        for i, o in enumerate(bays): light("LampLight_%02d" % i, "SPOT", o.matrix_world.translation - Vector((0, 0, 0.4)))
        for o in src.objects:
            if o.name.startswith("CB_LIGHT_BEACON_0") and _region(o.matrix_world, o): light("Door%sBeaconL" % o.name[-1], "POINT", o.matrix_world.translation + Vector((0, 0, 0.15)))
        for k, arm in enumerate(ARMS):   # art bible: safety-orange warning light over each working robot cell
            b = bpy.data.objects[arm + "_BASE"].matrix_world.translation
            light("RobotWarn%dFire" % k, "POINT", b + Vector((0.6, -0.6, 2.6)))
        light("DockWarnFire", "POINT", Vector((-8.0, -33.5, 3.2)))
        for k in (1, 2, 3):   # the smelters' charging doors face the camera (-Y side)
            sm = bpy.data.objects["CB_MACH_SMELTER_A_00%d" % k]
            pts = [sm.matrix_world @ Vector(c) for c in sm.bound_box]
            light("Smelter%dFire" % k, "POINT", Vector(((min(p.x for p in pts) + max(p.x for p in pts)) / 2, min(p.y for p in pts) - 0.6, 1.6)))

        # item prototypes for the belts (named like menu_stage.py so MenuFactory finds them; Look styles them by material)
        def proto(name, mat, prim, **kw):
            getattr(bpy.ops.mesh, prim)(**kw); o = bpy.context.active_object; o.name = "Proto_Item_" + name
            m = bpy.data.materials.get(mat) or bpy.data.materials.new(mat)
            if m not in made_mats and m.users == 0: made_mats.append(m)
            o.data.materials.append(m); made_meshes.append(o.data); return o
        far = (0, -200, 0)
        if "CB_CONV_TOTE" in bpy.data.meshes:   # the detailed Euro container (T20); the arm's own tote may be hidden by animation
            tote_mesh = bpy.data.meshes["CB_CONV_TOTE"].copy(); made_meshes.append(tote_mesh)
            tote_mesh.transform(Matrix.Translation((0, 0, 0)))
        if tote_mesh:   # the belts carry the same totes the arms hold
            lo = Vector([min(v.co[i] for v in tote_mesh.vertices) for i in range(3)]); hi = Vector([max(v.co[i] for v in tote_mesh.vertices) for i in range(3)])
            tote_mesh.transform(Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))))   # origin at the bottom centre: the game sets items ON the belt
            o = bpy.data.objects.new("Proto_Item_crate", tote_mesh); o.location = far; coll.objects.link(o)
            mats.update(m for m in tote_mesh.materials if m)   # the belts' totes may be the only users of their material
        else: proto("crate", "Crate", "primitive_cube_add", size=0.5, location=(far[0], far[1], 0.25))
        o = proto("ore", "IronOre", "primitive_ico_sphere_add", subdivisions=1, radius=0.22, location=(2, -200, 0.18)); o.scale = (1, 0.8, 0.7)
        o = proto("plate", "IronPlate", "primitive_cube_add", size=1, location=(4, -200, 0.04)); o.scale = (0.6, 0.45, 0.08)
        o = proto("coil", "CopperCoil", "primitive_cylinder_add", vertices=24, radius=0.22, depth=0.36, location=(6, -200, 0.22), rotation=(math.radians(90), 0, 0))
        for o in exp.objects:
            if o.name.startswith("Proto_"): o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "menu_materials.json"), "w", encoding="utf-8") as f:
            table = material_table(sorted(mats, key=lambda m: m.name if m else ""))
            if FLOOR["mat"] in table and os.path.exists(os.path.join(OUT, "menu_floor.png")):   # baked by bake_floor()
                table[FLOOR["mat"]].update({"tex": "menu_floor", "x0": FLOOR["x0"], "y0": FLOOR["y0"], "size": FLOOR["size"]})
            export_textures(table, mats)
            apply_families(table)
            json.dump(table, f, indent=1, sort_keys=True)
        path = os.path.join(OUT, "menu_factory.fbx")
        bpy.ops.export_scene.fbx(filepath=path, use_selection=False, object_types={"MESH", "EMPTY", "LIGHT"},
                                 apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                                 use_mesh_modifiers=True, mesh_smooth_type="FACE", bake_anim=False, add_leaf_bones=False)
        print("menu stage:", path, "| triangles", tris, "| static meshes", sum(1 for o in exp.objects if o.name.startswith("Static")),
              "| lamps", len(bays), "| materials", len(mats), "| trolley", trolley is not None)
        return path
    finally:
        if bpy.context.object and bpy.context.object.mode != "OBJECT": bpy.ops.object.mode_set(mode="OBJECT")
        for o in list(exp.objects): bpy.data.objects.remove(o)
        bpy.data.scenes.remove(exp)
        for me in made_meshes:
            if me.name in bpy.data.meshes and me.users == 0: bpy.data.meshes.remove(me)
        for ld in made_lights:
            if ld.name in bpy.data.lights and ld.users == 0: bpy.data.lights.remove(ld)
        for m in made_mats:
            if m.name in bpy.data.materials and m.users == 0: bpy.data.materials.remove(m)
        win.scene = old_scene
