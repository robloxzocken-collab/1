# Anime character recreation findings

## Target and constraints

- Primary reference: the four anime-style images with long reddish-brown hair and blue eyes.
- Main outfit: a non-explicit blue-and-white beach outfit with a pleated skirt.
- Blender was not installed locally. Blender 4.2.23 LTS and MPFB2 2.0.18 run remotely on Modal CPUs.
- Modal OAuth completed in the `robloxzocken` workspace. The API token was not printed or requested; the OAuth callback is loopback-only.

## Implementation

- MPFB2 commit: `30c159e4632ce72a6c0c6ec9650987cf432608cc`.
- MPFB2 creates an adult female base mesh with 19,158 vertices and editable shape keys.
- Procedural additions cover the hair cap and locks, almond eyes and irises, clothing, stage, lights, and cameras.
- Rendering uses CPU Cycles with denoising. Each iteration produces a full-body render, a portrait, a Blender project, a manifest, and a render log.

## Render iterations

- **v1:** Established the complete pipeline. Findings: eyes were too large, hair looked helmet-like, skin was overexposed, and clothing had intersection artifacts.
- **v2:** Reduced and embedded the eyes, darkened the hair, warmed the skin, smoothed the skirt pleats, and added a blue backdrop. Findings: vertical bangs still covered the face, lips were too prominent, and straps looked like cords.
- **v3:** Added side-swept bangs, smaller lips, flat straps, and a shorter top. Findings: the face was readable, but some hair roots looked spike-like.
- **v4:** Moved hair roots into the cap and adjusted the hairline. Findings: the full-body model and outfit are usable, while the fringe remains stylized and the facial likeness is approximate.
- **v5:** Used Humanoit Hair Studio's no-pack `authorHair` path with an original 78-lock recipe and 5,000 sampled strands. The strand flow is smoother, but the cap is too visible, the strands are too sparse/stringy, and the fringe obscures too much of the face. The next iteration needs denser coverage, a shorter central fringe, and a better-blended hairline.
- **v6:** Increased the Humanoit recipe to 84 locks and 10,000 strands, added crown coverage, shortened the central fringe, reduced eye size/protrusion, and added hair-cap micro-texture. The hair is denser, but the cap still reads too smoothly and the side-swept locks remain too heavy over the face.

## Verification

- Remote MPFB2 smoke test passed and reported the expected adult body and landmark groups.
- All four render archives completed with `CHARACTER_OK`; no Blender Python exceptions or missing-target warnings were reported.
- Rendered PNGs for v1 through v4 are included under `character_recreation/progress/`.
- The final Blender project and selected render will be added after the last visual check.
