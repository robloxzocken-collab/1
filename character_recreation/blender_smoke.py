import importlib
import sys

import bpy
from mathutils import Vector


def dynamic_import(absolute_package_str, key):
    for module_name in list(sys.modules):
        if module_name.endswith(absolute_package_str):
            module = importlib.import_module(module_name)
            if hasattr(module, key):
                return getattr(module, key)
    raise ValueError(f"No module found with name ending in {absolute_package_str}")


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mpfb")

HumanService = dynamic_import("mpfb.services.humanservice", "HumanService")
TargetService = dynamic_import("mpfb.services.targetservice", "TargetService")

macro = TargetService.get_default_macro_info_dict()
macro.update(
    {
        "gender": 0.0,
        "age": 0.5,
        "muscle": 0.35,
        "weight": 0.4,
        "proportions": 0.65,
        "height": 0.55,
        "cupsize": 0.6,
        "firmness": 0.55,
        "race": {"asian": 0.0, "caucasian": 1.0, "african": 0.0},
    }
)
body = HumanService.create_human(scale=0.1, macro_detail_dict=macro)
body.name = "Anime_Body_MPFB2"

print("SMOKE_BODY", body.name, len(body.data.vertices), len(body.data.shape_keys.key_blocks))
print("SMOKE_OBJECTS", [(obj.name, obj.type) for obj in bpy.context.scene.objects])
print("SMOKE_GROUPS", [group.name for group in body.vertex_groups])
print("SMOKE_SHAPE_KEYS", [key.name for key in list(body.data.shape_keys.key_blocks)[:30]])
coords = [body.matrix_world @ vertex.co for vertex in body.data.vertices]
print(
    "SMOKE_BOUNDS",
    tuple(min(co[i] for co in coords) for i in range(3)),
    tuple(max(co[i] for co in coords) for i in range(3)),
)
print("SMOKE_MATERIALS", [material.name if material else None for material in body.data.materials])
keys = body.data.shape_keys
basis = keys.key_blocks[0]
deformed = [point.co.copy() for point in basis.data]
for key in list(keys.key_blocks)[1:]:
    if abs(key.value) < 0.000001:
        continue
    for index, point in enumerate(key.data):
        deformed[index] += (point.co - basis.data[index].co) * key.value
world_coords = [body.matrix_world @ co for co in deformed]
for group_name in [
    "joint-l-eye",
    "joint-r-eye",
    "joint-head",
    "joint-mouth",
    "joint-l-hand",
    "joint-r-hand",
    "joint-l-foot-1",
    "joint-r-foot-1",
    "joint-pelvis",
    "joint-spine-4",
    "joint-l-shoulder",
    "joint-r-shoulder",
]:
    group = body.vertex_groups.get(group_name)
    if group is None:
        print("LANDMARK", group_name, None)
        continue
    indices = [
        vertex.index
        for vertex in body.data.vertices
        if any(item.group == group.index and item.weight > 0.5 for item in vertex.groups)
    ]
    if not indices:
        print("LANDMARK", group_name, None)
        continue
    center = sum((world_coords[index] for index in indices), Vector()) / len(indices)
    print("LANDMARK", group_name, tuple(center), len(indices))
bpy.ops.wm.save_as_mainfile(filepath="/tmp/mpfb-smoke.blend")
print("SMOKE_OK")
