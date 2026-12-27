from pathlib import Path

import modal

ROOT = Path(__file__).parent
BLENDER_VERSION = "4.2.23"
MPFB_COMMIT = "30c159e4632ce72a6c0c6ec9650987cf432608cc"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install(
        [
            "curl",
            "xz-utils",
            "libgl1",
            "libglib2.0-0",
            "libx11-6",
            "libxext6",
            "libxi6",
            "libxrender1",
            "libxfixes3",
            "libxkbcommon0",
            "libsm6",
            "libice6",
            "libxrandr2",
            "libxcursor1",
            "libxinerama1",
            "libxxf86vm1",
        ]
    )
    .run_commands(
        [
            "mkdir -p /opt/blender /opt/mpfb2 /root/.config/blender/4.2/extensions/user_default /opt/character",
            f"curl -fsSL https://download.blender.org/release/Blender4.2/blender-{BLENDER_VERSION}-linux-x64.tar.xz -o /tmp/blender.tar.xz && tar -xJf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 && rm /tmp/blender.tar.xz",
            f"curl -fsSL https://github.com/makehumancommunity/mpfb2/archive/{MPFB_COMMIT}.tar.gz -o /tmp/mpfb2.tar.gz && tar -xzf /tmp/mpfb2.tar.gz -C /opt/mpfb2 --strip-components=1 && rm /tmp/mpfb2.tar.gz",
            "cp -a /opt/mpfb2/src/mpfb /root/.config/blender/4.2/extensions/user_default/mpfb",
        ]
    )
    .add_local_file(str(ROOT / "blender_smoke.py"), "/opt/character/blender_smoke.py")
    .add_local_file(str(ROOT / "blender_character.py"), "/opt/character/blender_character.py")
    .add_local_file(str(ROOT / "humanoit_hair.json"), "/opt/character/humanoit_hair.json")
)

app = modal.App("anime-character-recreation")


@app.function(image=image, cpu=2, memory=4096, timeout=600)
def smoke_test():
    import os
    import subprocess

    env = os.environ.copy()
    result = subprocess.run(
        [
            "/opt/blender/blender",
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            "/opt/character/blender_smoke.py",
        ],
        capture_output=True,
        text=True,
        timeout=480,
        env=env,
    )
    log = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(log[-16000:])
    return log.encode()


@app.function(image=image, cpu=1, memory=1024, timeout=120)
def inspect_extensions():
    import os
    import subprocess

    expression = """
import bpy
print('EXTENSION_OPS', dir(bpy.ops.extensions))
repos = bpy.context.preferences.extensions.repos
print('REPOS', [(repo.name, repo.module, repo.directory, repo.enabled) for repo in repos])
print('REPOS_RNA', list(repos.bl_rna.properties.keys()))
for name in dir(bpy.ops.extensions):
    if name.startswith(('repo_', 'package_')):
        try:
            op = getattr(bpy.ops.extensions, name)
            print('OP', name, list(op.get_rna_type().properties.keys()))
        except Exception as exc:
            print('OP_ERROR', name, type(exc).__name__)
"""
    result = subprocess.run(
        [
            "/opt/blender/blender",
            "--background",
            "--factory-startup",
            "--python-expr",
            expression,
        ],
        capture_output=True,
        text=True,
        timeout=90,
        env=os.environ.copy(),
    )
    return (result.stdout + result.stderr).encode()


@app.function(image=image, cpu=4, memory=8192, timeout=1800)
def render_character():
    import io
    import os
    from pathlib import Path
    import subprocess
    import zipfile

    output_dir = Path("/tmp/character-output")
    output_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "/opt/blender/blender",
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            "/opt/character/blender_character.py",
            "--",
            "--output-dir",
            str(output_dir),
            "--samples",
            "24",
            "--resolution",
            "900",
            "--humanoit-hair",
            "/opt/character/humanoit_hair.json",
        ],
        capture_output=True,
        text=True,
        timeout=1500,
        env=os.environ.copy(),
    )
    log = result.stdout + result.stderr
    (output_dir / "render_log.txt").write_text(log)
    if result.returncode:
        raise RuntimeError(log[-20000:])
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name in ["character.blend", "render.png", "portrait.png", "manifest.json", "render_log.txt"]:
            path = output_dir / name
            if path.exists():
                archive.write(path, name)
    return archive_buffer.getvalue()
