# Substance Hair System

Python plugin prototype for **Adobe Substance 3D Painter 11.x** that builds scalp hair texture maps directly on a head mesh from a painted mask. It is designed for cards-free/game-head workflows where hair is represented as layered texture detail over skin instead of transparent planes.

## What the plugin does

The plugin opens a Painter dock named **Substance Hair System** and generates a procedural hair pass from:

- a grayscale **scalp mask** (white = hair growth area),
- an optional RGB **flow/orientation map** (red/green vector field),
- density, length, layer count, strand width, color variation, height, roughness, and seed settings.

It writes these texture maps as uncompressed TGA files:

- `*_basecolor.tga` — multi-color layered strand color;
- `*_height.tga` — strand relief suitable for height/normal conversion;
- `*_roughness.tga` — anisotropic-looking roughness breakup;
- `*_anisotropy_angle.tga` — grayscale angle map for direction-aware hair shaders;
- `*_mask.tga` — the resolved mask used by generation.

Painter's scripting API does not expose a true geometry hair-particle system for emitting strands on a mesh. This plugin therefore implements a texture-space particle/stroke system: follicle particles are sampled inside the mask, marched along the orientation field, and rasterized into layered procedural maps. That gives controllable scalp hair texture without alpha planes.

## Installation

See the full step-by-step guide in [`INSTALL.md`](INSTALL.md). In short, copy the `substance_hair_system/` package into Painter's Python plugins directory:

- Windows: `Documents/Adobe/Adobe Substance 3D Painter/python/plugins/`
- macOS: `Documents/Adobe/Adobe Substance 3D Painter/python/plugins/`
- Linux: `Documents/Adobe/Adobe Substance 3D Painter/python/plugins/`

Restart Painter, then enable it from **Python > substance_hair_system**. Do not install both the folder plugin and `substance_hair_system_plugin.py` at the same time unless you intentionally want two Python-menu entries.

## Recommended workflow

1. Paint or import a white-on-black scalp mask at the target texture resolution.
2. Paint a flow/orientation map where red/green encodes tangent direction. If no flow map is supplied, the plugin falls back to a procedural crown flow.
3. Generate maps from the dock.
4. Import the generated TGAs as project resources or let the plugin attempt best-effort import.
5. Create/fill layers using:
   - base color from `basecolor`, masked by `mask`;
   - height from `height` at a subtle value;
   - roughness from `roughness`;
   - `anisotropy_angle` in `Anisotropy Angle` or a user channel consumed by a custom shader.
6. Use `shaders/scalp_hair_orientation.glsl` as a starting custom shader if you need viewport feedback from the orientation map.

## Notes for Painter 11

Painter 10.1+ moved plugins to PySide6. This plugin targets Painter 11/current Qt6-based builds and imports PySide6 directly. The generator core is dependency-free Python so it can be unit-tested outside Painter.
