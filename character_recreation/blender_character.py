import argparse
import importlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def dynamic_import(absolute_package_str, key):
    for module_name in list(sys.modules):
        if module_name.endswith(absolute_package_str):
            module = importlib.import_module(module_name)
            if hasattr(module, key):
                return getattr(module, key)
    raise ValueError(f"No module found with name ending in {absolute_package_str}")


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="/tmp/character-output")
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--resolution", type=int, default=900)
    parser.add_argument("--humanoit-hair", default="/opt/character/humanoit_hair.json")
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    return parser.parse_args(args)


def deformed_coordinates(obj):
    keys = obj.data.shape_keys
    if keys is None or not keys.key_blocks:
        return [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    basis = keys.key_blocks[0]
    coordinates = [point.co.copy() for point in basis.data]
    for key in list(keys.key_blocks)[1:]:
        if abs(key.value) < 0.000001:
            continue
        for index, point in enumerate(key.data):
            coordinates[index] += (point.co - basis.data[index].co) * key.value
    return [obj.matrix_world @ coordinate for coordinate in coordinates]


def group_indices(obj, group_name, threshold=0.5):
    group = obj.vertex_groups.get(group_name)
    if group is None:
        return []
    return [
        vertex.index
        for vertex in obj.data.vertices
        if any(item.group == group.index and item.weight >= threshold for item in vertex.groups)
    ]


def center_of(coordinates, indices):
    if not indices:
        return None
    return sum((coordinates[index] for index in indices), Vector()) / len(indices)


def bounds_of(coordinates):
    return (
        Vector(tuple(min(coordinate[i] for coordinate in coordinates) for i in range(3))),
        Vector(tuple(max(coordinate[i] for coordinate in coordinates) for i in range(3))),
    )


def make_toon_material(name, color, emission_strength=0.08, size=0.65):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    toon = nodes.new("ShaderNodeBsdfToon")
    toon.component = "DIFFUSE"
    toon.inputs["Color"].default_value = (*color, 1.0)
    toon.inputs["Size"].default_value = size
    toon.inputs["Smooth"].default_value = 0.12
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1.0)
    emission.inputs["Strength"].default_value = emission_strength
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.08
    material.node_tree.links.new(toon.outputs[0], mix.inputs[1])
    material.node_tree.links.new(emission.outputs[0], mix.inputs[2])
    material.node_tree.links.new(mix.outputs[0], output.inputs["Surface"])
    material.diffuse_color = (*color, 1.0)
    return material


def make_emission_material(name, color, strength=0.5):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1.0)
    emission.inputs["Strength"].default_value = strength
    material.node_tree.links.new(emission.outputs[0], output.inputs["Surface"])
    material.diffuse_color = (*color, 1.0)
    return material


def assign_material(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)


def create_mesh_object(name, vertices, faces, material, root=None, smooth=True):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if root is not None:
        obj.parent = root
    if material is not None:
        assign_material(obj, material)
    for polygon in mesh.polygons:
        polygon.use_smooth = smooth
    return obj


def create_uv_sphere(name, location, scale, material, root=None, segments=32, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    if root is not None:
        obj.parent = root
    assign_material(obj, material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def create_face_disc(name, center, width, height, material, root=None, almond=False, segments=24):
    center_x, center_y, center_z = center
    if almond:
        outline = [
            (-1.0, 0.0),
            (-0.65, 0.55),
            (-0.25, 0.85),
            (0.25, 0.85),
            (0.65, 0.55),
            (1.0, 0.0),
            (0.65, -0.45),
            (0.25, -0.65),
            (-0.25, -0.65),
            (-0.65, -0.45),
        ]
    else:
        outline = [
            (math.cos(math.tau * index / segments), math.sin(math.tau * index / segments))
            for index in range(segments)
        ]
    vertices = [(center_x, center_y, center_z)]
    vertices.extend((center_x + x * width, center_y, center_z + y * height) for x, y in outline)
    faces = [(0, index + 1, (index + 1) % len(outline) + 1) for index in range(len(outline))]
    return create_mesh_object(name, vertices, faces, material, root=root, smooth=False)


def create_curve(name, points, radius, material, root=None):
    curve = bpy.data.curves.new(name + "_Curve", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 12
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, coordinate in zip(spline.bezier_points, points):
        point.co = coordinate
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    if root is not None:
        obj.parent = root
    assign_material(obj, material)
    return obj


def create_ribbon(name, points, widths, normal, material, root=None, thickness=0.002, subdivide=True):
    points = [Vector(point) for point in points]
    normal_vector = Vector(normal).normalized()
    vertices = []
    for index, point in enumerate(points):
        previous = points[max(0, index - 1)]
        following = points[min(len(points) - 1, index + 1)]
        tangent = (following - previous).normalized()
        side = tangent.cross(normal_vector)
        if side.length < 0.0001:
            side = Vector((1.0, 0.0, 0.0))
        side.normalize()
        half_width = widths[index] * 0.5
        vertices.extend([point - side * half_width, point + side * half_width])
    faces = []
    for index in range(len(points) - 1):
        faces.append((index * 2, index * 2 + 1, index * 2 + 3, index * 2 + 2))
    obj = create_mesh_object(name, vertices, faces, material, root=root)
    solidify = obj.modifiers.new("Hair_or_cloth_thickness", "SOLIDIFY")
    solidify.thickness = thickness
    if subdivide:
        subdivision = obj.modifiers.new("Soft_ribbon_edges", "SUBSURF")
        subdivision.levels = 1
        subdivision.render_levels = 1
    return obj


def cross_section(coordinates, z, max_x=0.25, tolerance=0.035):
    nearby = [coordinate for coordinate in coordinates if abs(coordinate.z - z) < tolerance and abs(coordinate.x) < max_x]
    if not nearby:
        nearby = sorted(coordinates, key=lambda coordinate: abs(coordinate.z - z))[:200]
    minimum, maximum = bounds_of(nearby)
    center_x = (minimum.x + maximum.x) * 0.5
    center_y = (minimum.y + maximum.y) * 0.5
    radius_x = max(0.04, (maximum.x - minimum.x) * 0.5)
    radius_y = max(0.04, (maximum.y - minimum.y) * 0.5)
    return center_x, center_y, radius_x, radius_y


def create_band(name, coordinates, z_levels, material, root=None, segments=64, offset=0.006, consistent=False):
    vertices = []
    faces = []
    fixed_section = cross_section(coordinates, z_levels[0]) if consistent else None
    for z in z_levels:
        center_x, center_y, radius_x, radius_y = fixed_section or cross_section(coordinates, z)
        for index in range(segments):
            angle = math.tau * index / segments
            vertices.append(
                (
                    center_x + (radius_x + offset) * math.cos(angle),
                    center_y + (radius_y + offset) * math.sin(angle),
                    z,
                )
            )
    for level in range(len(z_levels) - 1):
        for index in range(segments):
            next_index = (index + 1) % segments
            faces.append(
                (
                    level * segments + index,
                    level * segments + next_index,
                    (level + 1) * segments + next_index,
                    (level + 1) * segments + index,
                )
            )
    obj = create_mesh_object(name, vertices, faces, material, root=root)
    solidify = obj.modifiers.new("Cloth_thickness", "SOLIDIFY")
    solidify.thickness = 0.003
    return obj


def create_jagged_trim(name, coordinates, z, material, root=None, segments=64):
    vertices = []
    faces = []
    center_x, center_y, radius_x, radius_y = cross_section(coordinates, z)
    for index in range(segments):
        angle = math.tau * index / segments
        bottom_z = z - 0.006 + (0.008 if index % 2 else -0.004)
        for radius_offset, height in [(0.012, z + 0.010), (0.012, bottom_z)]:
            vertices.append(
                (
                    center_x + (radius_x + radius_offset) * math.cos(angle),
                    center_y + (radius_y + radius_offset) * math.sin(angle),
                    height,
                )
            )
    for index in range(segments):
        next_index = (index + 1) % segments
        faces.append((index * 2, next_index * 2, next_index * 2 + 1, index * 2 + 1))
    obj = create_mesh_object(name, vertices, faces, material, root=root)
    solidify = obj.modifiers.new("Trim_thickness", "SOLIDIFY")
    solidify.thickness = 0.002
    return obj


def create_skirt(name, coordinates, material, root=None, segments=128):
    center_x, center_y, waist_x, waist_y = cross_section(coordinates, 1.0)
    vertices = []
    faces = []
    ring_count = 6
    for ring in range(ring_count):
        t = ring / (ring_count - 1)
        z = 1.0 - 0.22 * t
        pleat = 0.004 + 0.014 * t
        for index in range(segments):
            angle = math.tau * index / segments
            wave = math.sin(angle * 12.0)
            radius_x = waist_x * (1.0 + 0.38 * t) + wave * pleat
            radius_y = waist_y * (1.0 + 0.38 * t) + wave * pleat
            vertices.append(
                (
                    center_x + radius_x * math.cos(angle),
                    center_y + radius_y * math.sin(angle),
                    z,
                )
            )
    for ring in range(ring_count - 1):
        for index in range(segments):
            next_index = (index + 1) % segments
            faces.append(
                (
                    ring * segments + index,
                    ring * segments + next_index,
                    (ring + 1) * segments + next_index,
                    (ring + 1) * segments + index,
                )
            )
    obj = create_mesh_object(name, vertices, faces, material, root=root)
    solidify = obj.modifiers.new("Pleated_cloth_thickness", "SOLIDIFY")
    solidify.thickness = 0.002
    subdivision = obj.modifiers.new("Soft_pleats", "SUBSURF")
    subdivision.levels = 1
    subdivision.render_levels = 1
    return obj, (center_x, center_y, waist_x, waist_y)


def point_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_area_light(name, location, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    point_at(obj, (0.0, 0.0, 1.0))
    return obj


def create_humanoit_hair(data, head_minimum, head_maximum, root, hair, hair_dark, hair_highlight):
    source_origin = Vector(data["scalpOrigin"])
    target_center = (head_minimum + head_maximum) * 0.5
    scale_x = (head_maximum.x - head_minimum.x) * 0.5 / 0.084
    scale_depth = (head_maximum.y - head_minimum.y) * 0.5 / 0.105
    scale_height = (head_maximum.z - head_minimum.z) * 0.5 / 0.111
    lock_specs = {lock["index"]: lock for lock in data["locks"]}
    vertices = []
    faces = []
    material_indices = []
    for curve_index, curve in enumerate(data["curves"]):
        lock = lock_specs.get(curve["lock"], {})
        points = []
        for point in curve["points"]:
            relative = Vector(point) - source_origin
            points.append(
                Vector(
                    (
                        target_center.x + relative.x * scale_x,
                        target_center.y - relative.z * scale_depth,
                        target_center.z + relative.y * scale_height,
                    )
                )
            )
        base_width = 0.00095 * (0.82 + lock.get("widthMm", 20) / 55.0)
        start = len(vertices)
        for station, point in enumerate(points):
            previous = points[max(0, station - 1)]
            following = points[min(len(points) - 1, station + 1)]
            tangent = (following - previous).normalized()
            radial = point - target_center
            if radial.length < 0.0001:
                radial = Vector((0.0, -1.0, 0.0))
            side = tangent.cross(radial)
            if side.length < 0.0001:
                side = tangent.cross(Vector((0.0, -1.0, 0.0)))
            if side.length < 0.0001:
                side = Vector((1.0, 0.0, 0.0))
            side.normalize()
            t = station / (len(points) - 1)
            taper = (0.74 + 0.26 * math.sin(math.pi * t)) * (1.0 - 0.92 * max(0.0, (t - 0.72) / 0.28))
            if station == 0:
                taper *= 0.78
            half_width = base_width * taper * 0.5
            vertices.extend([tuple(point - side * half_width), tuple(point + side * half_width)])
        for station in range(len(points) - 1):
            faces.append((start + station * 2, start + station * 2 + 1, start + station * 2 + 3, start + station * 2 + 2))
            if station < 2 and curve_index % 2 == 0:
                material_indices.append(1)
            elif curve_index % 13 == 0 and 3 <= station < len(points) - 4:
                material_indices.append(2)
            else:
                material_indices.append(0)
    obj = create_mesh_object("Hair_Humanoit_authored_strands", vertices, faces, hair, root=root)
    obj.data.materials.append(hair_dark)
    obj.data.materials.append(hair_highlight)
    for polygon, material_index in zip(obj.data.polygons, material_indices):
        polygon.material_index = material_index
    obj["humanoit_source"] = data.get("source", "Humanoit Hair Studio")
    obj["humanoit_curve_count"] = len(data["curves"])
    obj["humanoit_lock_count"] = len(data["locks"])
    print("HUMANOIT_HAIR", len(data["locks"]), len(data["curves"]), "SCALE", scale_x, scale_depth, scale_height)
    return obj


def main():
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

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

    extra_targets = {
        "head-round": 0.20,
        "head-scale-horiz-incr": 0.25,
        "head-scale-vert-incr": 0.10,
        "chin-width-decr": 0.20,
        "chin-height-decr": 0.12,
        "l-eye-scale-incr": 0.10,
        "r-eye-scale-incr": 0.10,
        "nose-scale-horiz-decr": 0.36,
        "nose-scale-depth-decr": 0.32,
        "mouth-scale-horiz-decr": 0.18,
        "mouth-scale-vert-decr": 0.12,
        "measure-waist-circ-decr": 0.20,
        "measure-hips-circ-incr": 0.10,
        "upperlegs-height-incr": 0.15,
        "lowerlegs-height-incr": 0.10,
    }
    loaded_targets = []
    for target_name, value in extra_targets.items():
        target_path = TargetService.target_full_path(target_name)
        if target_path is None:
            print("TARGET_NOT_FOUND", target_name)
            continue
        TargetService.load_target(body, target_path, weight=value, name=target_name)
        loaded_targets.append({"name": target_name, "value": value})

    coordinates = deformed_coordinates(body)
    minimum, maximum = bounds_of(coordinates)
    scale_factor = 1.68 / (maximum.z - minimum.z)
    body.scale = tuple(component * scale_factor for component in body.scale)
    bpy.context.view_layer.update()
    coordinates = deformed_coordinates(body)
    minimum, maximum = bounds_of(coordinates)
    body.location.z -= minimum.z
    bpy.context.view_layer.update()
    coordinates = deformed_coordinates(body)

    root = bpy.data.objects.new("Anime_Character_Root", None)
    bpy.context.collection.objects.link(root)
    body.parent = root

    skin = make_toon_material("Skin_warm_peach", (0.68, 0.45, 0.34), emission_strength=0.03, size=0.85)
    lip_pink = make_toon_material("Lips_soft_rose", (0.60, 0.28, 0.26), emission_strength=0.03, size=0.70)
    hair = make_toon_material("Hair_reddish_brown", (0.20, 0.035, 0.025), emission_strength=0.03, size=0.55)
    hair_dark = make_toon_material("Hair_dark_roots", (0.11, 0.018, 0.014), emission_strength=0.02, size=0.60)
    hair_highlight = make_toon_material("Hair_copper_highlights", (0.38, 0.080, 0.045), emission_strength=0.06, size=0.45)
    hair_nodes = hair.node_tree.nodes
    hair_links = hair.node_tree.links
    hair_noise = hair_nodes.new("ShaderNodeTexNoise")
    hair_noise.inputs["Scale"].default_value = 180.0
    hair_noise.inputs["Detail"].default_value = 2.0
    hair_noise.inputs["Roughness"].default_value = 0.65
    hair_bump = hair_nodes.new("ShaderNodeBump")
    hair_bump.inputs["Strength"].default_value = 0.28
    hair_bump.inputs["Distance"].default_value = 0.0015
    hair_links.new(hair_noise.outputs["Fac"], hair_bump.inputs["Height"])
    hair_toon = next(node for node in hair_nodes if node.type == "BSDF_TOON")
    hair_links.new(hair_bump.outputs["Normal"], hair_toon.inputs["Normal"])
    eye_white = make_toon_material("Eye_soft_white", (0.90, 0.92, 1.0), emission_strength=0.10, size=0.80)
    iris_blue = make_emission_material("Iris_vivid_blue", (0.025, 0.12, 0.72), strength=0.40)
    iris_light = make_emission_material("Iris_cyan_ring", (0.08, 0.42, 0.95), strength=0.45)
    pupil_black = make_emission_material("Pupil_deep_blue_black", (0.003, 0.006, 0.018), strength=0.10)
    lash_dark = make_toon_material("Lashes_dark_brown", (0.055, 0.018, 0.014), emission_strength=0.02, size=0.50)
    blue_cloth = make_toon_material("Cloth_cobalt_blue", (0.025, 0.080, 0.35), emission_strength=0.03, size=0.68)
    white_cloth = make_toon_material("Cloth_soft_white", (0.78, 0.84, 0.96), emission_strength=0.04, size=0.75)
    sand = make_toon_material("Stage_warm_sand", (0.68, 0.50, 0.32), emission_strength=0.02, size=0.85)
    sky_backdrop = make_emission_material("Stage_sky_backdrop", (0.45, 0.70, 0.95), strength=0.55)

    assign_material(body, skin)
    body.data.materials.append(lip_pink)
    lip_indices = set(group_indices(body, "lips", threshold=0.20))
    for polygon in body.data.polygons:
        lip_votes = sum(index in lip_indices for index in polygon.vertices)
        if lip_votes == len(polygon.vertices):
            polygon.material_index = 1
    visible_indices = set(group_indices(body, "body", threshold=0.25))
    if not visible_indices:
        visible_indices = set(range(len(body.data.vertices)))
    visible_coordinates = [coordinates[index] for index in sorted(visible_indices)]

    eye_data = {}
    for side, joint_name, helper_name in [
        ("L", "joint-l-eye", "helper-l-eye"),
        ("R", "joint-r-eye", "helper-r-eye"),
    ]:
        joint_center = center_of(coordinates, group_indices(body, joint_name))
        helper_indices = group_indices(body, helper_name, threshold=0.2)
        lid_indices = group_indices(body, f"joint-{side.lower()}-upperlid") + group_indices(
            body, f"joint-{side.lower()}-lowerlid"
        )
        surface_indices = helper_indices + lid_indices
        surface_y = min((coordinates[index].y for index in surface_indices), default=joint_center.y - 0.03)
        eye_data[side] = {
            "center": joint_center,
            "surface_y": surface_y,
            "helper_center": center_of(coordinates, helper_indices),
        }
        print("EYE_LANDMARK", side, tuple(joint_center), surface_y)

    eye_z = sum(data["center"].z for data in eye_data.values()) * 0.5
    head_coordinates = [
        coordinate
        for coordinate in visible_coordinates
        if coordinate.z > eye_z - 0.10 and abs(coordinate.x) < 0.25
    ]
    head_minimum, head_maximum = bounds_of(head_coordinates)
    head_width = head_maximum.x - head_minimum.x
    head_top = head_maximum.z
    eye_surface_y = min(data["surface_y"] for data in eye_data.values())
    print("HEAD_BOUNDS", tuple(head_minimum), tuple(head_maximum), "WIDTH", head_width)

    for side, data in eye_data.items():
        center = data["center"]
        x = center.x * 1.15
        z = center.z + 0.004
        surface_y = data["surface_y"]
        eye_width = max(0.018, head_width * 0.115)
        eye_height = eye_width * 0.58
        create_face_disc(
            f"Eye_{side}_white",
            (x, surface_y - 0.001, z),
            eye_width,
            eye_height,
            eye_white,
            root=root,
            almond=True,
        )
        create_face_disc(
            f"Eye_{side}_iris_ring",
            (x, surface_y - 0.002, z),
            eye_width * 0.56,
            eye_height * 0.82,
            iris_light,
            root=root,
        )
        create_face_disc(
            f"Eye_{side}_iris",
            (x, surface_y - 0.003, z),
            eye_width * 0.42,
            eye_height * 0.68,
            iris_blue,
            root=root,
        )
        create_face_disc(
            f"Eye_{side}_pupil",
            (x, surface_y - 0.004, z),
            eye_width * 0.22,
            eye_height * 0.50,
            pupil_black,
            root=root,
        )
        create_face_disc(
            f"Eye_{side}_highlight_large",
            (x - eye_width * 0.20, surface_y - 0.005, z + eye_height * 0.32),
            eye_width * 0.14,
            eye_height * 0.16,
            eye_white,
            root=root,
            segments=16,
        )
        create_face_disc(
            f"Eye_{side}_highlight_small",
            (x + eye_width * 0.22, surface_y - 0.005, z - eye_height * 0.18),
            eye_width * 0.07,
            eye_height * 0.08,
            eye_white,
            root=root,
            segments=12,
        )
        create_curve(
            f"Eye_{side}_upper_lash",
            [
                (x - eye_width * 0.95, surface_y - 0.005, z + eye_height * 0.45),
                (x, surface_y - 0.008, z + eye_height * 0.88),
                (x + eye_width * 0.95, surface_y - 0.005, z + eye_height * 0.45),
            ],
            0.0012,
            lash_dark,
            root=root,
        )
        create_curve(
            f"Eye_{side}_eyebrow",
            [
                (x - eye_width * 0.85, surface_y - 0.002, z + eye_height * 1.45),
                (x, surface_y - 0.004, z + eye_height * 1.65),
                (x + eye_width * 0.85, surface_y - 0.002, z + eye_height * 1.40),
            ],
            0.0014,
            hair_dark,
            root=root,
        )

    scalp_indices = set(group_indices(body, "scalp", threshold=0.15))
    hair_vertices = []
    hair_faces = []
    vertex_map = {}
    head_center = center_of(coordinates, group_indices(body, "joint-head")) or Vector((0.0, 0.0, eye_z))
    for polygon in body.data.polygons:
        indices = list(polygon.vertices)
        if not any(index in scalp_indices for index in indices):
            continue
        if not all(index in visible_indices for index in indices):
            continue
        face_center = sum((coordinates[index] for index in indices), Vector()) / len(indices)
        face_center_z = face_center.z
        front_limit = eye_z + (0.075 if face_center.y < eye_surface_y + 0.03 else 0.025)
        if face_center_z < front_limit:
            continue
        mapped = []
        for index in indices:
            if index not in vertex_map:
                coordinate = coordinates[index]
                radial = coordinate - head_center
                if radial.length < 0.0001:
                    radial = Vector((0.0, 0.0, 1.0))
                vertex_map[index] = len(hair_vertices)
                hair_vertices.append(coordinate + radial.normalized() * 0.005)
            mapped.append(vertex_map[index])
        hair_faces.append(mapped)
    if not hair_faces:
        for polygon in body.data.polygons:
            indices = list(polygon.vertices)
            if not all(index in visible_indices for index in indices):
                continue
            face_center = sum((coordinates[index] for index in indices), Vector()) / len(indices)
            if face_center.z < head_top - 0.10:
                continue
            if face_center.y < eye_surface_y + 0.025 and face_center.z < head_top - 0.035:
                continue
            mapped = []
            for index in indices:
                if index not in vertex_map:
                    coordinate = coordinates[index]
                    radial = coordinate - head_center
                    vertex_map[index] = len(hair_vertices)
                    hair_vertices.append(coordinate + radial.normalized() * 0.005)
                mapped.append(vertex_map[index])
            hair_faces.append(mapped)
    hair_cap = create_mesh_object("Hair_fitted_cap", hair_vertices, hair_faces, hair, root=root)
    hair_solidify = hair_cap.modifiers.new("Hair_cap_thickness", "SOLIDIFY")
    hair_solidify.thickness = 0.002
    hair_subdivision = hair_cap.modifiers.new("Hair_cap_softness", "SUBSURF")
    hair_subdivision.levels = 1
    hair_subdivision.render_levels = 1

    humanoit_hair_data = json.loads(Path(args.humanoit_hair).read_text())
    create_humanoit_hair(
        humanoit_hair_data,
        head_minimum,
        head_maximum,
        root,
        hair,
        hair_dark,
        hair_highlight,
    )

    create_band("Outfit_blue_top", visible_coordinates, [1.17, 1.21, 1.25, 1.29], blue_cloth, root=root, offset=0.014)
    create_band("Outfit_white_lower_trim", visible_coordinates, [1.158, 1.172], white_cloth, root=root, offset=0.012)
    create_jagged_trim("Outfit_white_jagged_upper_trim", visible_coordinates, 1.29, white_cloth, root=root)
    for side in [-1, 1]:
        create_ribbon(
            f"Outfit_blue_strap_{side}",
            [
                (side * 0.095, -0.125, 1.27),
                (side * 0.130, -0.070, 1.34),
                (side * 0.135, 0.000, 1.36),
                (side * 0.110, 0.075, 1.27),
            ],
            [0.018, 0.018, 0.018, 0.018],
            (0.0, 0.0, 1.0),
            blue_cloth,
            root=root,
            thickness=0.002,
        )

    skirt, skirt_dimensions = create_skirt("Outfit_white_pleated_skirt", visible_coordinates, white_cloth, root=root)
    create_band("Outfit_blue_waistband", visible_coordinates, [0.99, 1.03], blue_cloth, root=root, offset=0.012, consistent=True)
    center_x, center_y, waist_x, waist_y = skirt_dimensions
    bow_x = center_x - waist_x - 0.018
    bow_y = center_y - waist_y * 0.65
    bow_z = 1.005
    for side in [-1, 1]:
        loop = create_uv_sphere(
            f"Outfit_bow_loop_{side}",
            (bow_x + side * 0.020, bow_y, bow_z),
            (0.026, 0.012, 0.020),
            blue_cloth,
            root=root,
            segments=24,
            rings=12,
        )
        loop.rotation_euler[1] = side * 0.45
    create_uv_sphere("Outfit_bow_knot", (bow_x, bow_y - 0.008, bow_z), (0.015, 0.012, 0.017), blue_cloth, root=root)
    for side in [-1, 1]:
        create_ribbon(
            f"Outfit_bow_tail_{side}",
            [
                (bow_x + side * 0.008, bow_y - 0.004, bow_z - 0.012),
                (bow_x + side * 0.020, bow_y - 0.006, bow_z - 0.065),
                (bow_x + side * 0.030, bow_y - 0.002, bow_z - 0.115),
            ],
            [0.022, 0.020, 0.012],
            (0.0, -1.0, 0.0),
            blue_cloth,
            root=root,
            subdivide=False,
        )

    bpy.ops.mesh.primitive_plane_add(size=200.0, location=(0.0, 0.0, -0.035))
    ground = bpy.context.object
    ground.name = "Stage_sand_ground"
    assign_material(ground, sand)
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 2.5, 2.5), rotation=(math.pi / 2, 0.0, 0.0))
    backdrop = bpy.context.object
    backdrop.name = "Stage_blue_backdrop"
    assign_material(backdrop, sky_backdrop)

    world = bpy.data.worlds.new("Stage_sky_world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.65, 0.80, 1.0, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    bpy.context.scene.world = world

    add_area_light("Light_key", (2.5, -4.0, 4.5), 260.0, 4.0, (1.0, 0.88, 0.75))
    add_area_light("Light_fill", (-3.0, -2.0, 3.0), 160.0, 3.0, (0.72, 0.84, 1.0))
    add_area_light("Light_rim", (0.0, 3.0, 4.0), 240.0, 3.0, (1.0, 0.72, 0.55))

    camera_data = bpy.data.cameras.new("Camera_full_body")
    camera = bpy.data.objects.new("Camera_full_body", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (2.5, -6.0, 2.4)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 2.05
    point_at(camera, (0.0, 0.0, 0.88))
    bpy.context.scene.camera = camera

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x = args.resolution
    scene.render.resolution_y = int(args.resolution * 4 / 3)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.3
    scene.render.filepath = str(output_dir / "render.png")

    scene["character_style"] = "Anime recreation from four supplied references"
    scene["body_generator"] = "MPFB2 2.0.18"
    scene["hair_generator"] = "Humanoit Hair Studio authorHair with an original lock recipe"
    scene["humanoit_lock_count"] = len(humanoit_hair_data["locks"])
    scene["humanoit_curve_count"] = len(humanoit_hair_data["curves"])
    scene["mpfb2_commit"] = "30c159e4632ce72a6c0c6ec9650987cf432608cc"
    scene["outfit"] = "Non-explicit blue and white beach outfit"
    bpy.ops.wm.save_as_mainfile(filepath=str(output_dir / "character.blend"))
    bpy.ops.render.render(write_still=True)

    camera.location = (0.7, -3.2, 1.68)
    camera_data.ortho_scale = 0.54
    point_at(camera, (0.0, -0.04, 1.50))
    scene.render.resolution_x = args.resolution
    scene.render.resolution_y = args.resolution
    scene.render.filepath = str(output_dir / "portrait.png")
    bpy.ops.render.render(write_still=True)

    camera.location = (2.5, -6.0, 2.4)
    camera_data.ortho_scale = 2.05
    point_at(camera, (0.0, 0.0, 0.88))
    scene.render.resolution_x = args.resolution
    scene.render.resolution_y = int(args.resolution * 4 / 3)
    scene.render.filepath = str(output_dir / "render.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(output_dir / "character.blend"))

    manifest = {
        "blender_version": bpy.app.version_string,
        "mpfb2_version": "2.0.18",
        "mpfb2_commit": "30c159e4632ce72a6c0c6ec9650987cf432608cc",
        "hair_generator": "Humanoit Hair Studio authorHair",
        "humanoit_locks": len(humanoit_hair_data["locks"]),
        "humanoit_curves": len(humanoit_hair_data["curves"]),
        "body_vertices": len(body.data.vertices),
        "body_shape_keys": len(body.data.shape_keys.key_blocks),
        "loaded_targets": loaded_targets,
        "objects": len(scene.objects),
        "mesh_objects": len([obj for obj in scene.objects if obj.type == "MESH"]),
        "render": "render.png",
        "portrait": "portrait.png",
        "blend_file": "character.blend",
        "samples": args.samples,
        "resolution": args.resolution,
        "eye_landmarks": {side: tuple(data["center"]) for side, data in eye_data.items()},
        "head_bounds": [tuple(head_minimum), tuple(head_maximum)],
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("CHARACTER_OK", json.dumps(manifest))


if __name__ == "__main__":
    main()
