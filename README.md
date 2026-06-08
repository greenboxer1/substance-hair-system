# Substance Hair System

Python plugin prototype for **Adobe Substance 3D Painter 11.x** that generates scalp hair **inside Painter** from painted control layers/channels. It is designed for cards-free/game-head workflows where hair is a transparent material pass over the skin texture, not black pixels on empty scalp areas and not transparent planes.

## What the plugin does now

The plugin opens a Painter dock named **Substance Hair System**. The preferred workflow is no longer “save a mask image somewhere and re-import it”. Instead you paint simple grayscale controls in Painter and tell the plugin which document channels contain them:

1. **Hair presence / mask** — where hair exists at all. White = hair, black = no hair.
2. **Hair length map** — white = longer strands, black = very short strands.
3. **Hair density map** — white = dense follicles, black = sparse/no follicles.
4. **Flow angle map** — optional grayscale direction/orientation control. If you do not provide it, the generator uses a procedural crown flow.

A practical setup is to create paint/fill layers named for example `SHS Presence`, `SHS Length`, `SHS Density`, and `SHS Flow`, enable a dedicated **User** channel on each layer, then select those channels in the dock (`user0`, `user1`, `user2`, `user3`, etc.). Painter's Python API exports those document channels to a project-local cache and the plugin immediately imports the generated result back as Painter resources.

The generated material maps are:

- `*_basecolor.tga` — layered strand color;
- `*_height.tga` — subtle strand relief;
- `*_roughness.tga` — roughness breakup;
- `*_anisotropy_angle.tga` — orientation for anisotropic/specular hair shaders;
- `*_opacity.tga` — transparency mask so areas without hair reveal the skin layers below;
- `*_mask.tga` / `*_hair_presence.tga` — resolved presence mask;
- `*_length_control.tga` — resolved length guide;
- `*_density_control.tga` — resolved density guide.

These files are cached in a stable project-local `.substance_hair_system_cache` folder only because Painter resources must be imported from bitmap files. The artist-facing workflow remains inside Painter.

## Inside-Painter workflow

1. Add User channels for controls in Texture Set Settings if needed (for example `user0`, `user1`, `user2`, `user3`).
2. Create normal Painter paint/fill layers for control maps:
   - `SHS Presence` painted white only on the scalp;
   - `SHS Length` white on top/crown, darker near temples/hairline for shorter hair;
   - `SHS Density` white in dense zones, gray/black in sparse zones;
   - optional `SHS Flow` grayscale angle map.
3. In the **Substance Hair System** dock, choose those channels in **Hair presence / mask**, **Hair length map**, **Hair density map**, and optional **Flow angle map**.
4. Adjust density, length, layer count, strand width, height, temple shortening, crown boost, and seed.
5. Leave **Auto update after parameter changes** enabled for a near-real-time preview at 512/1024. Raise resolution for final generation.
6. Click **Generate and apply inside Painter**. The plugin imports the generated maps as session resources and attempts to create/update SHS fill layers. If Painter's layerstack API cannot bind textures automatically in your exact build, the imported resources are selected in the Shelf/Assets UI and can be dropped into the layer channels manually.

## Flow without painting a vector map

You do **not** have to paint an RGB flow map. If the flow channel is left as `<none / procedural>`, the plugin creates a crown-like default direction field. If you want control, paint a grayscale angle map in a User channel: different gray values rotate strand direction. This is much easier than painting red/green vector flow.

## Transparency over skin

No-hair regions are not meant to be visible black pixels. The plugin generates an `opacity` map from the presence mask and imports it with the material maps. Use that opacity map on the hair fill layer/mask so the underlying skin layers remain visible wherever presence is black.

## Installation

See [`INSTALL.md`](INSTALL.md). In short, copy only the `substance_hair_system/` package into Painter's Python plugins directory and run **Python > substance_hair_system**.
