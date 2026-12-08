# Swap the factory's hand-made prop meshes for the downloaded CGTrader/BlendKit models (C:\Users\carlos\Codebound_3D\Imported).
# Run inside Blender with Codebound_Environment.blend open:
#   exec(open(r"C:\Users\carlos\Desktop\Jogo_CODEFACT\Codebound\Tools\art\swap_assets.py", encoding="utf-8").read()); swap_all()
# Each entry replaces one shared mesh: every object that used it (instances keep their transforms and names) now shows the
# new model, scaled uniformly to fit inside the old bounding box, bottom-centred like the old one. The old mesh is kept
# as <name>_OLD (fake user), so restore_all() puts everything back. Asset materials are tagged cb_asset so
# menu_stage_t17.py keeps their own UVs and exports their textures instead of box-mapping a flat colour.
import bpy, math, os
from mathutils import Matrix, Vector

IMP = r"C:\Users\carlos\Codebound_3D\Imported"
LIB = "CB_ASSET_LIB"   # scene holding the imported sources (SRC_<key> collections)

# target mesh -> (source collection, source object names or None for all, z rotation deg, decimate ratio or None)
SWAPS = {
    "CB_CONV_TOTE": ("SRC_bin", None, 90, 0.08),                    # Plastic Storage Bin (CGTrader, dimensionDazzle)
    "CB_ROB_PALLET": ("SRC_pallet", None, 90, None),                # Pallet (CGTrader, propsforgames)
    "CB_FILL_SHELF": ("SRC_shelf", None, 0, None),                  # Warehouse Storage Rack (CGTrader, retopo-studios)
    "CB_ELEC_TRANSFORMER_A_PROTO": ("SRC_transformer", ["Transformer_01"], 0, None),   # Electrical Transformer (CGTrader, abistar)
    "CB_INFRA_TANK_A": ("SRC_tank", None, 0, None),                 # Low-Poly Industrial Storage Tank (CGTrader)
    "CB_ELEC_DB_PROTO": ("SRC_ebox", None, 90, None),               # Electrical Boxes A (CGTrader, luchadordev), stretched to the old box
    "CB_PROP_DRUM_BLUE": ("SRC_barrels", ["barrel_optimized"], 0, None),     # PBR Rusty Barrel Pack geometry, painted with
    "CB_PROP_DRUM_RUST": ("SRC_barrels", ["barrel_optimized"], 0, None),     # the old drum's own colour (the pack's maps
    "CB_PROP_DRUM_YELLOW": ("SRC_barrels", ["barrel_optimized"], 0, None),   # were not downloaded)
    # BlendKit (SRC_bk_<key>, see BLENDKIT); a (x, z) rotation stands lying-down models up
    "CB_PROP_EXTINGUISHER": ("SRC_bk_extinguisher", None, 0, 0.06),
    "CB_PROP_WORKBENCH": ("SRC_bk_workbench", None, 0, 0.25),
    "CB_LIGHT_WALLPACK_PROTO": ("SRC_bk_walllamp", None, (90, 90), None),
    "CB_LIGHT_EXIT_SIGN_PROTO": ("SRC_bk_exitsign", None, (90, 0), None),
    "CB_ELEC_ROBOT_CONTROLLER_PROTO": ("SRC_bk_ctrlpanel", None, (90, 0), None),
}
STRETCH = {"CB_ELEC_DB_PROTO"}                 # boxes: fill the old bounding box exactly (wall cabinets keep their depth)
OLD_PAINT = {"CB_PROP_DRUM_BLUE": "CB_MAT_PIPE_AIR_BLUE_001", "CB_PROP_DRUM_RUST": "CB_MAT_METAL_OXIDIZED_001",
             "CB_PROP_DRUM_YELLOW": "CB_MAT_PAINT_YELLOW_001"}   # the old drums' body paint (one material each)


CGT = os.path.join(IMP, "cgtrader")
WALK = os.path.join(CGT, "pipe_walkway")
# SRC_<key>: (file under Imported\cgtrader, object names to append from a .blend or None, texture folder for FBX/OBJ or None,
#            texture file prefix inside that folder)
SOURCES = {
    "bin": ("plastic_storage_bin/Container.glb", None, None, ""),
    "pcrates": ("plastic_crates/Crate.glb", None, None, ""),
    "shelf": ("warehouse_rack/Shelf_Fbx.fbx", None, "warehouse_rack/Textures", "Shelf_"),
    "barrels": ("barrels/barrels.blend", ["barrel_optimized"], None, ""),
    "pallet": ("pallet/Pallete_Render.blend", ["Pallete"], None, ""),
    "transformer": ("transformer/Transformer.blend", ["Transformer_01", "Transformer_02"], None, ""),
    "crate": ("industrial_crate/Crate_01.blend", ["Crate_green", "Crate_brown", "Crate_blue"], None, ""),
    "tank": ("storage_tank/Vertical+Storage+Tank+MAT.blend", "mesh", None, ""),
    "ebox": ("electrical_boxes/electricalboxA_2018.FBX", None, "electrical_boxes", "electricalboxes_"),
    "ac": ("ac_units/Ac units.blend", "all", None, ""),
    "pipe_long": ("modular_pipes/ModularPipesZipped/SM_LongPipe.fbx", None, "modular_pipes/ModularPipesZipped", "T_PipesMetal_"),
    "pipe_90": ("modular_pipes/ModularPipesZipped/SM_90Bend.fbx", None, "modular_pipes/ModularPipesZipped", "T_PipesMetal_"),
    "walk_floor": ("pipe_walkway/Floor Peice/Floor Peice 1 FBX.fbx", None, "pipe_walkway/Floor Peice/Texture Set 1 Version 1/Material_Floor Peice VER 1 PAINTER File", "OPENPBR_SHADER1_"),
    "walk_rail": ("pipe_walkway/Floor Railing/Railing FBX Export.fbx", None, "pipe_walkway/Floor Railing/Texture Set 1/Material_Railing PAINTER File", "OPENPBR_SHADER1_"),
    "walk_support": ("pipe_walkway/Floor Support Peice/Floor Support Peice FBX.fbx", None, "pipe_walkway/Floor Support Peice/Texture Set 1/Material_Floor Support Peice VER 1 PAINTER File", "OPENPBR_SHADER1_"),
    "walk_pipe": ("pipe_walkway/Large Size Straight Pipe/Large Size Straight Pipe FBX Export.fbx", None, "pipe_walkway/Large Size Straight Pipe/Texture Set 1/Material_Large Straight Pipe PAINTER File", "OPENPBR_SHADER1_"),
}

# BlendKit models (free, CC0 / Royalty Free), downloaded by the logged-in BlendKit add-on into SRC_bk_<key>
BLENDKIT = {
    "extinguisher": "19c4abfd-7291-4b19-9735-cff824d2d630", "workbench": "963e9e81-5f1d-438e-999a-be237ccf2b80",
    "toolbox": "a2099540-6c06-4178-9a6b-ced9ddf0afe0", "carton": "a5cd4142-45df-4e60-bd96-48e938eb51eb",
    "walllamp": "95b63d06-e83e-4788-ba4b-a310786ce7f0",   # fence ffa069e3 dropped: ~8k tris of real wire per panel x 122
    "exitsign": "b10260fb-dea2-4f7f-915d-caf15eaf24ec", "ctrlpanel": "014eedf5-987a-4dd2-952e-ce4822fdf1a9",
    "stairs": "c2ec9f25-dbc8-4a7e-abd0-28220e0ef1c5", "drill": "9c2c1a6e-6eaa-4459-b2df-39bc7e6d868c",
    "valve": "40820c5c-f3f1-4ff2-bb6e-bfd8de760007", "duct_turn": "5f1dae4e-6670-44f5-97f6-ca80a9c0c7f6",
    "duct_straight": "4cde10af-7825-4a80-a3cc-dea0af549bc2", "oilpallet": "7f3df26a-408e-4901-a6cb-bead1e63182e",
    "cart": "c9448c66-cbf0-468a-972e-a6d462e454f3", "ecabinet": "653afd97-5bd1-4c1a-b4cf-045535f9edda",
}


def download_blendkit():
    """Queue every missing BLENDKIT model (the add-on downloads asynchronously, in the background)."""
    lib = bpy.data.scenes.get(LIB) or bpy.data.scenes.new(LIB)
    win = bpy.context.window; old_scene = win.scene; win.scene = lib
    try:
        for i, (key, aid) in enumerate(BLENDKIT.items()):
            c = bpy.data.collections.get("SRC_bk_" + key) or bpy.data.collections.new("SRC_bk_" + key)
            if c.name not in lib.collection.children: lib.collection.children.link(c)
            if not c.all_objects:
                bpy.ops.scene.blenderkit_download(asset_base_id=aid, target_collection=c.name, model_location=(i * 5.0, 300, 0))
    finally:
        win.scene = old_scene


def _rot(r):
    """z degrees, or (x, z): turn about z first, then about x."""
    rx, rz = r if isinstance(r, tuple) else (0, r)
    return Matrix.Rotation(math.radians(rx), 4, "X") @ Matrix.Rotation(math.radians(rz), 4, "Z")


def _pbr(mat, folder, prefix):
    """Wire base colour / normal / roughness / metallic maps from a texture folder into a fresh Principled material."""
    files = {f.lower(): os.path.join(folder, f) for f in os.listdir(folder) if f.startswith(prefix)}
    def find(*keys):
        return next((p for f, p in files.items() if any(k in f for k in keys)), None)
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(p.outputs[0], out.inputs[0])
    def tex(path, colour):
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(path, check_existing=True)
        if not colour: n.image.colorspace_settings.name = "Non-Color"
        return n
    if (f := find("basecolor", "base_color", "albedo")): nt.links.new(tex(f, True).outputs[0], p.inputs["Base Color"])
    if (f := find("normal")) and "basecolornormal" not in f.lower():
        nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tex(f, False).outputs[0], nm.inputs["Color"]); nt.links.new(nm.outputs[0], p.inputs["Normal"])
    if (f := find("roughness")): nt.links.new(tex(f, False).outputs[0], p.inputs["Roughness"])
    if (f := find("metallic")) and "occlusion" not in f.lower(): nt.links.new(tex(f, False).outputs[0], p.inputs["Metallic"])


def import_sources():
    """Bring every downloaded model into the CB_ASSET_LIB scene (one SRC_<key> collection each); existing ones are kept."""
    lib = bpy.data.scenes.get(LIB) or bpy.data.scenes.new(LIB)
    win = bpy.context.window; old_scene = win.scene; win.scene = lib
    try:
        for key, (rel, names, texdir, prefix) in SOURCES.items():
            cname = "SRC_" + key
            if cname in bpy.data.collections and bpy.data.collections[cname].all_objects: continue
            c = bpy.data.collections.get(cname) or bpy.data.collections.new(cname)
            if c.name not in lib.collection.children: lib.collection.children.link(c)
            path = os.path.join(CGT, rel)
            before = set(bpy.data.objects)
            if path.lower().endswith(".blend"):
                with bpy.data.libraries.load(path) as (src, dst):
                    if names == "mesh": dst.objects = [n for n in src.objects if n.startswith("mesh")]
                    elif names == "all": dst.objects = list(src.objects)
                    else: dst.objects = [n for n in src.objects if n in names]
                new = [o for o in dst.objects if o]
            else:
                (bpy.ops.import_scene.gltf if path.lower().endswith(".glb") else bpy.ops.import_scene.fbx)(filepath=path)
                new = list(set(bpy.data.objects) - before)
            for o in new:
                if o.type not in {"MESH", "EMPTY"}: bpy.data.objects.remove(o); continue
                for uc in list(o.users_collection): uc.objects.unlink(o)
                c.objects.link(o)
                if texdir and o.type == "MESH":
                    if not o.data.materials: o.data.materials.append(bpy.data.materials.new(key))   # some FBX parts carry no material
                    for m in o.data.materials:
                        if m and not m.get("cb_pbr"): _pbr(m, os.path.join(CGT, texdir), prefix); m["cb_pbr"] = True
            print("import:", key, len(c.all_objects), "objects")
    finally:
        win.scene = old_scene


def _bbox(points):
    lo = Vector([min(p[i] for p in points) for i in range(3)]); hi = Vector([max(p[i] for p in points) for i in range(3)])
    return lo, hi


def build(target, src_coll, names, rot_z, ratio):
    """One mesh from the source objects (world transforms applied), rotated, decimated, fitted into target's box."""
    old = bpy.data.meshes[target]
    srcs = [o for o in bpy.data.collections[src_coll].all_objects if o.type == "MESH" and (names is None or o.name in names)]
    dg = bpy.context.evaluated_depsgraph_get()
    import bmesh
    bm = bmesh.new()
    for o in srcs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        me.transform(o.matrix_world)
        # keep one UV layer, named like the factory's, so joins don't split it
        while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
        if me.uv_layers: me.uv_layers[0].name = "UVMap"
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    new = bpy.data.meshes.new(target + "_NEW")
    bm.to_mesh(new); bm.free()
    _remap_materials(new, srcs)   # bmesh drops the material list; face indices are still per source
    new.transform(_rot(rot_z))
    if ratio:
        o = bpy.data.objects.new("_dec", new); bpy.context.scene.collection.objects.link(o)
        mod = o.modifiers.new("dec", "DECIMATE"); mod.ratio = ratio; mod.use_collapse_triangulate = True
        red = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(o); bpy.data.meshes.remove(new); new = red; new.name = target + "_NEW"
    lo, hi = _bbox([v.co for v in new.vertices]); olo, ohi = _bbox([v.co for v in old.vertices])
    ratios = [(ohi[i] - olo[i]) / max(1e-6, hi[i] - lo[i]) for i in range(3)]
    s = min(ratios)
    S = Matrix.Diagonal((*ratios, 1)) if target in STRETCH else Matrix.Scale(s, 4)
    c, oc = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)), Vector(((olo.x + ohi.x) / 2, (olo.y + ohi.y) / 2, olo.z))
    new.transform(Matrix.Translation(oc) @ S @ Matrix.Translation(-c))
    if target in OLD_PAINT:
        new.materials.clear(); new.materials.append(bpy.data.materials[OLD_PAINT[target]])
        new.polygons.foreach_set("material_index", [0] * len(new.polygons))
        return new, s
    for m in new.materials:
        if m and not m.get("cb_asset"):
            m["cb_asset"] = True; m.name = "CB_AST_" + m.name   # prefix: no clash with the game's own material names
    return new, s


def _remap_materials(new, srcs):
    """bmesh.from_mesh keeps each face's material_index relative to its own source mesh; rebuild a joint slot list."""
    slots, offs = [], []
    for o in srcs:
        offs.append([]);
        for m in o.data.materials:
            if m not in slots: slots.append(m)
            offs[-1].append(slots.index(m))
    for m in slots: new.materials.append(m)
    # faces were appended source by source: walk them in the same order
    counts = [len(o.data.polygons) for o in srcs]
    idx = [0] * len(new.polygons); new.polygons.foreach_get("material_index", idx)
    k = 0
    for n, table in zip(counts, offs):
        for f in range(k, k + n):
            if table: idx[f] = table[min(idx[f], len(table) - 1)]
        k += n
    new.polygons.foreach_set("material_index", idx)


def swap_all():
    win = bpy.context.window; old_scene = win.scene
    win.scene = bpy.data.scenes[LIB]   # decimation needs a scene the temp object can live in
    report = []
    try:
        for target, (src, names, rot, ratio) in SWAPS.items():
            if target + "_OLD" in bpy.data.meshes: report.append((target, "already swapped")); continue
            old = bpy.data.meshes[target]
            new, s = build(target, src, names, rot, ratio)
            users = [o for o in bpy.data.objects if o.data == old]
            old.name = target + "_OLD"; old.use_fake_user = True
            new.name = target
            for o in users: o.data = new
            report.append((target, "%d objects, scale %.2f, %d faces" % (len(users), s, len(new.polygons))))
    finally:
        win.scene = old_scene
    for r in report: print("swap:", *r)
    return report


def restore_all():
    for target in SWAPS:
        if target + "_OLD" not in bpy.data.meshes: continue
        cur, old = bpy.data.meshes.get(target), bpy.data.meshes[target + "_OLD"]
        for o in bpy.data.objects:
            if o.data == cur: o.data = old
        if cur: cur.name = target + "_ASSET"
        old.name = target; old.use_fake_user = False


# ---------------------------------------------------------------- new props (models with no old counterpart)
# mesh CB_AST_<key>: (source collection, object names or None, z rotation deg or (x, z), decimate ratio or None, extra scale or (sx, sy, sz))
PROPS = {
    "crate_green": ("SRC_crate", ["Crate_green"], 0, None, 1.0),
    "crate_brown": ("SRC_crate", ["Crate_brown"], 0, None, 1.0),
    "crate_blue": ("SRC_crate", ["Crate_blue"], 0, None, 1.0),
    "pcrates": ("SRC_pcrates", None, 0, 0.012, 1.0),        # 665k faces in the download: decimated hard, it is seen from afar
    "ac": ("SRC_ac", ["Ac1"], 0, None, 1.0),
    "pipe_long": ("SRC_pipe_long", None, 0, None, 1.0),
    "walk_floor": ("SRC_walk_floor", None, 0, None, 100.0),  # the walkway pack imports at 1/100 (cm file under a 0.01 root)
    "walk_rail": ("SRC_walk_rail", None, 0, None, 100.0),
    "walk_support": ("SRC_walk_support", None, 0, None, 100.0),
    "walk_pipe": ("SRC_walk_pipe", None, 0, 0.5, 100.0),
    "toolbox": ("SRC_bk_toolbox", None, 0, None, 1.0),
    "carton": ("SRC_bk_carton", None, 0, None, 1.0),
    "stairs": ("SRC_bk_stairs", None, 0, None, (0.45, 0.315, 0.315)),   # 4.45 m catwalk stairs cut down to the 1.4 m walkway
    "drill": ("SRC_bk_drill", None, 0, 0.5, 1.0),
    "valve": ("SRC_bk_valve", None, 0, 0.3, 2.5),
    "duct_straight": ("SRC_bk_duct_straight", None, 0, None, 1.0),
    "duct_turn": ("SRC_bk_duct_turn", None, 0, None, 1.0),
    "oilpallet": ("SRC_bk_oilpallet", None, 0, None, 1.0),
    "cart": ("SRC_bk_cart", None, 0, 0.5, 1.0),
    "ecabinet": ("SRC_bk_ecabinet", None, 0, None, 1.0),
}
# placements in the factory (world metres, z rotation deg), all inside the menu camera's view, clear of the
# workstation spot (-4.5, -22) and the dock cell
PLACE = [
    # storage zone (the blue floor, x -2.7..8.5, y -26.5..-33): front row y = -27.8 of one crate kind, see tidy_layout
    ("crate_brown", (-1.9, -27.8, 0.0), 0), ("crate_brown", (-1.9, -27.8, 0.77), 0),
    ("crate_brown", (-0.5, -27.8, 0.0), 0), ("crate_brown", (-0.5, -27.8, 0.77), 0),
    ("oilpallet", (6.6, -29.6, 0.0), 0),   # liquids at the right of the middle row, beside the drum pallet
    ("carton", (1.0, -27.6, 0.0), 0), ("carton", (1.0, -28.0, 0.0), 0), ("carton", (1.0, -27.6, 0.31), 0), ("carton", (1.0, -28.0, 0.31), 0),
    ("carton", (1.0, -27.8, 0.62), 0),
    # HVAC units waiting to be installed: stored goods, front row right
    ("ac", (5.0, -27.8, 0.0), 90), ("ac", (6.6, -27.8, 0.0), 90),
    # (the workshop corner was dropped (user): cart, toolbox, drill press, cabinet and tote stack; meshes stay in PROPS)
    # (the pipe maintenance post was dropped (user): walkway, stairs, big pipe, valves and spare pipes; meshes stay in PROPS)
    # (the overhead air duct was dropped: it hung in mid-air with nothing holding it; its meshes stay in PROPS)
]


def build_prop(key):
    src, names, rot, ratio, extra = PROPS[key]
    name = "CB_AST_" + key
    if name in bpy.data.meshes: return bpy.data.meshes[name]
    srcs = [o for o in bpy.data.collections[src].all_objects if o.type == "MESH" and (names is None or o.name in names)]
    import bmesh
    dg = bpy.context.evaluated_depsgraph_get(); bm = bmesh.new()
    for o in srcs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        me.transform(o.matrix_world)
        while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
        if me.uv_layers: me.uv_layers[0].name = "UVMap"
        bm.from_mesh(me); bpy.data.meshes.remove(me)
    new = bpy.data.meshes.new(name); bm.to_mesh(new); bm.free()
    _remap_materials(new, srcs)
    new.transform(_rot(rot) @ (Matrix.Diagonal((*extra, 1)) if isinstance(extra, tuple) else Matrix.Scale(extra, 4)))
    if ratio:
        o = bpy.data.objects.new("_dec", new); bpy.context.scene.collection.objects.link(o)
        mod = o.modifiers.new("dec", "DECIMATE"); mod.ratio = ratio; mod.use_collapse_triangulate = True
        red = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(o); bpy.data.meshes.remove(new); new = red; new.name = name
    lo, hi = _bbox([v.co for v in new.vertices])
    new.transform(Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))))   # origin at the bottom centre
    for m in new.materials:
        if m and not m.get("cb_asset"): m["cb_asset"] = True; m.name = "CB_AST_" + m.name
    return new


def place_props():
    """(Re)build the CB_ASSET_PROPS collection in CB_Environment from PLACE."""
    env = bpy.data.scenes["CB_Environment"]
    win = bpy.context.window; old_scene = win.scene; win.scene = bpy.data.scenes[LIB]
    try:
        meshes = {k: build_prop(k) for k in {p[0] for p in PLACE}}
    finally:
        win.scene = old_scene
    coll = bpy.data.collections.get("CB_ASSET_PROPS") or bpy.data.collections.new("CB_ASSET_PROPS")
    if coll.name not in env.collection.children: env.collection.children.link(coll)
    for o in list(coll.objects): bpy.data.objects.remove(o)
    for i, (k, loc, rz) in enumerate(PLACE):
        o = bpy.data.objects.new("CB_AST_%s_%03d" % (k, i + 1), meshes[k]); coll.objects.link(o)
        o.location = loc; o.rotation_euler = (0, 0, math.radians(rz))
    print("props:", len(PLACE), "placed,", {k: len(m.polygons) for k, m in meshes.items()})


# ---------------------------------------------------------------- robot arms (BlendKit "Articulated Robot", CC0)
# The menu animates CB_ROB_ARM_A_<n>_TURRET/LOWER/UPPER/WRIST/TOOL by two-bone IK (MenuFactory.Rigs), so the BlendKit
# robot is cut into those joints: one mesh per joint, built around the joint's pivot. Every pivot is put on the robot's
# centre column (a point on the joint's own axis line), so the IK sees a planar arm with the tool under the wrist.
# The gripper keeps the robot's own mechanism: each moving bone (claws = FINGERL/FINGERR, parallel links, piston) is a
# piece under TOOL, pivoting on its bone head, with an empty <piece>OPEN holding the pose the robot's rig gives it fully
# open (sampled from the rig's Bone.014 slider); the game blends closed (as exported) -> open. An empty TIP marks the
# fingertip pads. Joint objects carry no rotation: each arm's pose is baked into its own copy of the meshes.
# The old joint meshes are kept as <name>_OLD.
ROBOT = os.path.join(IMP, "blendkit_articulated_robot_cc0.blend")
ARM_S, TOOL_S = 2.4, 2.4          # robot scale (2.6 m tall upright: reaches the dock end and the supply belt 2 m either side), gripper scale
PEDESTAL = 0.6                    # the robots stand on the old riser
TOOL_Z = 1.558                    # tool (flange) pivot on the robot's axis, rest pose, metres
# joint: (bones whose meshes move with it, pivot on the robot's axis in its rest pose, metres)
ARM_PARTS = {
    "TURRET": ({"Bone.001"}, 0.11),
    "LOWER": ({"Bone.002", "Bone.003"}, 0.335),
    "UPPER": ({"Bone.004", "Bone.005", "Bone.006"}, 0.915),
    "WRIST": ({"Bone.007"}, TOOL_Z),
    "TOOL": (None, TOOL_Z),        # everything left that does not move in the gripper: hand, motor, flange
}
# moving gripper bones -> piece name (no underscores: the exporter names joints after the last _ part)
GRIP = {"arn.007.l": "FINGERL", "arn.007.r": "FINGERR", "arn.006.l": "GLINKL", "arn.006.r": "GLINKR",
        "arn.002.l": "GBARL", "arn.003.r": "GBARR", "arn.002.r": "GPINR", "arn.001.l": "GROCKL", "arn.001.r": "GROCKR",
        "Bone.011": "GPISTON"}
TOTE_HALF_SHORT, TOTE_WALL = 0.215, 0.015   # the conveyor tote: the jaws close on its near long wall
ARM_POSE = (-28, -100, -52)       # shoulder lean, elbow bend, wrist (deg about the pitch axis): tool straight down


def _robot_sources():
    c = bpy.data.collections.get("SRC_robot")
    if c is None:
        lib = bpy.data.scenes[LIB]
        with bpy.data.libraries.load(ROBOT) as (src, dst): dst.objects = list(src.objects)
        c = bpy.data.collections.new("SRC_robot"); lib.collection.children.link(c)
        for o in dst.objects:
            if o is None: continue
            if o.type in {"CAMERA", "LIGHT"}: bpy.data.objects.remove(o); continue
            c.objects.link(o)
    arm = next(o for o in c.objects if o.type == "ARMATURE")
    arm.data.pose_position = "REST"
    for o in c.objects:
        for m in o.modifiers:
            if m.type == "SUBSURF": m.levels = 0   # the cage is already round enough at menu distance
    return arm, [o for o in c.objects if o.type == "MESH" and o.parent == arm]


def _joint_mesh(name, objs, pivot, scale, dg):
    """One mesh from robot parts, in the joint's local frame: (v - pivot) * scale, robot axes kept."""
    import bmesh
    bm = bmesh.new()
    for o in objs:
        e = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(e, preserve_all_data_layers=True, depsgraph=dg)
        me.transform(Matrix.Scale(scale, 4) @ Matrix.Translation(-pivot) @ e.matrix_world)
        while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
        if me.uv_layers: me.uv_layers[0].name = "UVMap"
        bm.from_mesh(me); bpy.data.meshes.remove(me)
    new = bpy.data.meshes.new(name); bm.to_mesh(new); bm.free()
    _remap_materials(new, objs)
    for m in new.materials:
        if m and not m.get("cb_asset"): m["cb_asset"] = True; m.name = "CB_AST_ROB_" + m.name
    return new


def _decimate(me, ratio):
    """Collapse-decimate a mesh in place (needs the current scene to link a temp object)."""
    o = bpy.data.objects.new("_dec", me); bpy.context.scene.collection.objects.link(o)
    mod = o.modifiers.new("dec", "DECIMATE"); mod.ratio = ratio; mod.use_collapse_triangulate = True
    red = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o); me.clear_geometry(); me.from_pydata([], [], [])
    import bmesh
    bm = bmesh.new(); bm.from_mesh(red); bm.to_mesh(me); bm.free(); bpy.data.meshes.remove(red)


def _grip_open_poses(arm):
    """Bone -> (rotation 3x3, head) when the robot's gripper slider (Bone.014) is fully open, robot frame."""
    pb = arm.pose.bones["Bone.014"]; lim = pb.constraints[0]
    arm.data.pose_position = "POSE"; pb.location.y = lim.max_y; bpy.context.view_layer.update()
    out = {}
    for b in GRIP:
        bo, bc = arm.matrix_world @ arm.pose.bones[b].matrix, arm.matrix_world @ arm.data.bones[b].matrix_local
        out[b] = (bo.to_3x3() @ bc.to_3x3().inverted(), bo.translation.copy())
    pb.location.y = 0; arm.data.pose_position = "REST"; bpy.context.view_layer.update()
    return out


def swap_arms():
    """(Re)build every CB_ROB_ARM_A_<n> from the BlendKit robot. Safe to run again: the hand-made joint meshes are kept
    once as *_OLD, each run rebuilds the robot meshes and poses from scratch."""
    win = bpy.context.window; old_scene = win.scene; win.scene = bpy.data.scenes[LIB]
    try:
        arm, parts = _robot_sources()
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        grip_objs = {b: [o for o in parts if o.parent_bone == b] for b in GRIP}
        taken = {o for l in grip_objs.values() for o in l} | {o for o in parts if o.parent_bone == "Bone"}
        tmpl, offs, opens = {}, {}, {}
        for j, (bones, z) in ARM_PARTS.items():
            objs = [o for o in parts if (o.parent_bone in bones if bones else o not in taken)]
            if bones: taken |= set(objs)
            tmpl[j] = _joint_mesh("_arm_tmpl_" + j, objs, Vector((0, 0, z)), TOOL_S if j == "TOOL" else ARM_S, dg)
            if j == "TOOL": _decimate(tmpl[j], 0.3)   # bevelled flange detail, unreadable at menu distance
            offs[j] = Vector((0, 0, (z - 0.11) * ARM_S))   # pivot height above the robot's turret pivot
        tool_pivot = Vector((0, 0, TOOL_Z))
        open_pose = _grip_open_poses(arm)
        for b, piece in GRIP.items():
            head = arm.matrix_world @ arm.data.bones[b].head_local
            tmpl[piece] = _joint_mesh("_arm_tmpl_" + piece, grip_objs[b], head, TOOL_S, dg)
            offs[piece] = (head - tool_pivot) * TOOL_S                     # from the tool pivot
            rd, head_open = open_pose[b]
            opens[piece] = (rd, (head_open - tool_pivot) * TOOL_S)
        claw_top = max((o.evaluated_get(dg).matrix_world @ v.co).z for o in grip_objs["arn.007.l"] for v in o.data.vertices)
        tip_off = Vector((0, 0, (claw_top - 0.025 - TOOL_Z) * TOOL_S))     # fingertip pads, closed
        base = _joint_mesh("_arm_tmpl_BASE", [o for o in parts if o.parent_bone == "Bone"], Vector((0, 0, 0)), ARM_S, dg)
    finally:
        win.scene = old_scene
    # the old riser stays under the robot's own base (one shared mesh: every base has the same yaw-free shape)
    riser = bpy.data.meshes.get("CB_ROB_ARM_A_BASE_MESH_OLD") or bpy.data.meshes["CB_ROB_ARM_A_BASE_MESH"]
    import bmesh
    base.transform(Matrix.Translation((0, 0, PEDESTAL)))
    bm = bmesh.new(); bm.from_mesh(riser); bm.from_mesh(base)
    idx_new = [0] * len(base.polygons); base.polygons.foreach_get("material_index", idx_new)
    mats = list(riser.materials) + list(base.materials)
    bm.to_mesh(base); bm.free(); base.materials.clear()
    for m in mats: base.materials.append(m)
    idx_old = [0] * len(riser.polygons); riser.polygons.foreach_get("material_index", idx_old)
    base.polygons.foreach_set("material_index", idx_old + [i + len(riser.materials) for i in idx_new])

    joints = ["TURRET", "LOWER", "UPPER", "WRIST", "TOOL"]
    if "CB_ROB_ARM_A_TURRET_MESH_OLD" not in bpy.data.meshes:   # first run: keep the hand-made meshes
        for j in ["BASE", "TURRET", "LOWER", "UPPER", "WRIST", "TOOL", "FINGER"]:
            me = bpy.data.meshes["CB_ROB_ARM_A_%s_MESH" % j]; me.name += "_OLD"; me.use_fake_user = True
    old_base = bpy.data.meshes.get("CB_ROB_ARM_A_BASE_MESH")
    if old_base: old_base.name = "_arm_prev_base"
    base.name = "CB_ROB_ARM_A_BASE_MESH"
    a1, a2, a3 = (math.radians(a) for a in ARM_POSE)
    n, garbage, made = 0, set(), []
    for b in sorted((o for o in bpy.data.objects if o.name.startswith("CB_ROB_ARM_A_") and o.name.endswith("_BASE")), key=lambda o: o.name):
        key = b.name[:-len("_BASE")]
        obj = {j: bpy.data.objects.get(key + "_" + j) for j in joints}
        if any(v is None for v in obj.values()): continue
        tool = obj["TOOL"]
        for piece in GRIP.values():   # gripper pieces (and their open-pose empties) live under the tool
            for name, data in ((key + "_" + piece, None), (key + "_" + piece + "OPEN", "EMPTY")):
                if name in bpy.data.objects: continue
                o = bpy.data.objects.new(name, None if data else tmpl[piece])
                if data: o.empty_display_size = 0.05
                for c in tool.users_collection: c.objects.link(o)
                o.parent = tool
        if key + "_TIP" not in bpy.data.objects:
            o = bpy.data.objects.new(key + "_TIP", None); o.empty_display_size = 0.05
            for c in tool.users_collection: c.objects.link(o)
            o.parent = tool
        tote = bpy.data.objects.get(key + "_TOTE")
        for o in list(obj.values()) + [tote]:
            if o is not None and o.animation_data and o.animation_data.action:   # the old robot's demo moves: kept, unhooked
                o.animation_data.action.use_fake_user = True; o.animation_data.action = None
        garbage.add(b.data); b.data = base
        d = (b.matrix_world.to_3x3() @ Vector((0, 1, 0))); d.z = 0; d.normalize()   # the riser's facing
        R = Matrix.Rotation(math.atan2(-d.x, d.y), 4, "Z")   # robot +y (its bending side) -> d
        h = R @ Vector((1, 0, 0))   # pitch axis, and the jaws' closing direction
        Rl = Matrix.Rotation(a1, 4, h) @ R; Ru = Matrix.Rotation(a1 + a2, 4, h) @ R; Rw = Matrix.Rotation(a1 + a2 + a3, 4, h) @ R
        top = b.matrix_world.translation + Vector((0, 0, PEDESTAL + 0.11 * ARM_S))
        P = {"TURRET": top, "LOWER": top + R @ offs["LOWER"]}
        P["UPPER"] = P["LOWER"] + Rl @ (offs["UPPER"] - offs["LOWER"])
        P["WRIST"] = P["UPPER"] + Ru @ (offs["WRIST"] - offs["UPPER"])
        P["TOOL"] = P["WRIST"]
        rot = {"TURRET": R, "LOWER": Rl, "UPPER": Ru, "WRIST": Rw, "TOOL": Rw}
        for piece in GRIP.values(): P[piece] = P["TOOL"] + Rw @ offs[piece]; rot[piece] = Rw
        for j in joints + list(GRIP.values()):   # parents first; joints carry no rotation
            o = bpy.data.objects[key + "_" + j]; me = tmpl[j].copy(); me.name = "%s_%s_MESH" % (key, j); me.transform(rot[j])
            if o.data is not None: garbage.add(o.data)
            o.data = me; made.append((me, "%s_%s_MESH" % (key, j)))
            o.matrix_world = Matrix.Translation(P[j]); bpy.context.view_layer.update()
        R3 = Rw.to_3x3()
        for piece, (rd, off_open) in opens.items():
            e = bpy.data.objects[key + "_" + piece + "OPEN"]
            e.matrix_world = Matrix.Translation(P["TOOL"] + Rw @ off_open) @ (R3 @ rd @ R3.inverted()).to_4x4()
        tip = P["TOOL"] + Rw @ tip_off
        bpy.data.objects[key + "_TIP"].matrix_world = Matrix.Translation(tip)
        bpy.context.view_layer.update()
        if tote:   # the jaws hold the tote's long wall; the tote hangs beside the tip, its short side across the jaws
            tote.matrix_world = (Matrix.Translation(tip + h * (TOTE_HALF_SHORT - TOTE_WALL / 2) + Vector((0, 0, 0.09 - 0.338)))
                                 @ R @ Matrix.Rotation(math.radians(90), 4, "Z"))
            bpy.context.view_layer.update()
        n += 1
    for me in garbage | set(tmpl.values()) | {bpy.data.meshes.get("_arm_prev_base")}:
        if me is not None and me.users == 0 and not me.name.endswith("_OLD"): bpy.data.meshes.remove(me)
    for me, name in made: me.name = name   # the previous run's meshes are gone now: take the plain names back
    print("arms:", n, "rebuilt;", {j: len(m.polygons) for j, m in bpy.data.meshes.items() if j.startswith("CB_ROB_ARM_A_005_")})


# ---------------------------------------------------------------- what the menu camera sees: zones and one palette
# older fill objects moved into tidy zones: name -> (x, y, yaw deg); children and stacked pieces move with their base
TIDY = {
    # left aisle by the supply belt: roll cages in one row, then the loaded pallet and a spare one
    "CB_FILL_CAGES_018": (-11.5, -16.5, 90), "CB_FILL_CAGES_017": (-11.5, -17.5, 90),
    "CB_FILL_CAGES_048": (-11.5, -18.5, 90), "CB_FILL_CAGES_047": (-11.5, -19.5, 90),
    "CB_FILL_PALLETS_031": (-11.5, -21.0, 90), "CB_FILL_PALLETS_032": (-11.5, -22.2, 90),
    "CB_FILL_TRUCK_009": (-10.5, -13.35, 90), "CB_FILL_TRUCK_010": (-10.5, -12.5, 90),
    "CB_FILL_TRUCK_011": (-10.5, -12.5, 90), "CB_FILL_TRUCK_012": (-10.5, -12.5, 90),
    "CB_FILL_TRUCK_033": (-10.5, -10.35, 90), "CB_FILL_TRUCK_034": (-10.5, -9.5, 90),
    "CB_FILL_TRUCK_035": (-10.5, -9.5, 90), "CB_FILL_TRUCK_036": (-10.5, -9.5, 90),
    # storage zone: middle row y = -29.6, back row y = -31.4, 1.5 m pitch
    # one product per row: front crates (+ HVAC, PLACE), middle cartons then liquids, back cartons and spare pallets
    "CB_FILL_PALLETS_027": (-1.9, -29.6, 0), "CB_FILL_PALLETS_028": (-0.5, -29.6, 0),
    "CB_DENS_CARTON_STACK_008": (1.0, -29.6, 0), "CB_DENS_PALLET_015": (1.0, -29.6, 0),
    "CB_DENS_CARTON_STACK_007": (2.6, -29.6, 0), "CB_DENS_PALLET_014": (2.6, -29.6, 0),
    "CB_DENS_CARTON_STACK_005": (-1.9, -31.4, 0), "CB_DENS_PALLET_012": (-1.9, -31.4, 0),
    "CB_DENS_CARTON_STACK_006": (-0.5, -31.4, 0), "CB_DENS_PALLET_013": (-0.5, -31.4, 0),
    **{"CB_DENS_PALLET_%03d" % i: (1.0, -31.4, 0) for i in range(25, 34)},   # the spare pallet stack
    "CB_FILL_DRUMS_001": (5.0, -29.6, 0), "CB_FILL_DRUMS_002": (4.7, -29.9, 0), "CB_FILL_DRUMS_003": (4.7, -29.3, 0),
    "CB_FILL_DRUMS_004": (5.3, -29.9, 0), "CB_FILL_DRUMS_005": (5.3, -29.3, 0),
    # back of the hall: the staging line in front of the columns at y = -12, everything square to the hall
    "CB_FILL_CAGES_072": (2.6, -11.0, 0), "CB_FILL_CAGES_071": (3.6, -11.0, 0),
    "CB_FILL_SHELF_017": (10.5, -11.0, 0),
    "CB_FILL_PALLETS_007": (13.6, -11.0, 0), "CB_FILL_PALLETS_008": (15.0, -11.0, 0),
    "CB_FILL_PALLETS_040": (20.6, -11.0, 0), "CB_FILL_PALLETS_039": (22.0, -11.0, 0),
    "CB_FILL_CAGES_022": (24.5, -11.0, 0), "CB_FILL_CAGES_021": (25.5, -11.0, 0),
    # by the press: one line along x = 20 (cartons, coils, drums), drum pallet included
    "CB_FILL_PALLETS_036": (20.0, -18.6, 90), "CB_FILL_PALLETS_035": (20.0, -19.9, 90),
    "CB_FILL_COILS_020": (20.0, -21.5, 90), "CB_FILL_COILS_019": (20.0, -22.9, 90),
    "CB_FILL_DRUMS_016": (20.0, -25.4, 0), "CB_FILL_DRUMS_017": (19.7, -25.1, 0), "CB_FILL_DRUMS_018": (20.3, -25.1, 0),
    "CB_FILL_DRUMS_019": (19.7, -25.7, 0), "CB_FILL_DRUMS_020": (20.3, -25.7, 0),
}


def tidy_layout():
    for name, (x, y, yaw) in TIDY.items():
        o = bpy.data.objects[name]
        o.location.x, o.location.y = x, y; o.rotation_euler.z = math.radians(yaw)
    print("tidy:", len(TIDY), "objects placed")


def tidy_palette():
    """One look per prop family: brown crates (PLACE), galvanised grey ducts, blue plastic crates and drums."""
    for key in ("duct_straight", "duct_turn"):
        if "CB_AST_" + key not in bpy.data.meshes: continue   # not placed any more
        for m in bpy.data.meshes["CB_AST_" + key].materials:
            p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            p.inputs["Base Color"].default_value = (0.42, 0.44, 0.45, 1); p.inputs["Metallic"].default_value = 0.85
            p.inputs["Roughness"].default_value = 0.45
    me = bpy.data.meshes["CB_AST_pcrates"]   # three crate colours in one mesh: all take the blue one (as the belt totes)
    blue = [m.name for m in me.materials].index("CB_AST_m_crateA")
    me.polygons.foreach_set("material_index", [blue] * len(me.polygons))
    for n in ("CB_FILL_DRUMS_004", "CB_FILL_DRUMS_017", "CB_FILL_DRUMS_018", "CB_FILL_DRUMS_019"):
        bpy.data.objects[n].data = bpy.data.meshes["CB_PROP_DRUM_BLUE"]
    print("palette: ducts grey, plastic crates blue, drums blue")
