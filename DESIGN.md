# Design notes: scalp hair textures for Substance Painter 11

## Research summary

Adobe's current Painter plugin documentation describes Python plugins as scripts placed in `python/plugins`, with `start_plugin()` / `close_plugin()` entry points and UI registered through `substance_painter.ui`. Painter 10.1 and newer migrated plugins to Qt6/PySide6, so this implementation targets PySide6 directly for Painter 11.

Painter can write custom GLSL viewport shaders and expose document channels such as base color, roughness, height, normal, and anisotropy-related channels. The most reliable production path is therefore to generate and import texture maps rather than depend on undocumented brush internals.

The layer stack UI supports fill layers, masks, effects, anchor-driven workflows, and anisotropy channels, but public scripting coverage has changed between releases. For that reason the plugin treats generated bitmaps as the stable deliverable, imports them as resources, and includes only best-effort automatic layer creation.

## Chosen implementation

The plugin uses a texture-space particle system instead of mesh hair particles:

1. The artist paints normal Painter layers into document/User channels for presence, length, density, and optional flow angle.
2. The plugin exports those active-stack document channels to a project-local cache via Painter's export API, avoiding a manual external texture round trip.
3. Follicle particles are sampled inside the resolved presence mask with density-map weighted probability.
4. Each particle uses the length map plus procedural temple/crown bias so temples and hairline can be shorter while the crown/top remains longer.
5. Each particle marches along an angle-flow field or procedural crown fallback and is rasterized as a tapered strand.
6. Multiple procedural strata vary density, color, opacity, length, and width to build apparent volume on the skin surface.
7. The plugin imports the generated resources back into the Painter session and attempts a best-effort SHS fill-layer setup.

This matches the requirement of hair drawn directly on the head mesh, not on alpha cards. It also keeps the workflow compatible with games or look-dev setups where the final material uses base color, height/normal, roughness, and an orientation/anisotropy map.

## Map usage

- `basecolor`: visible strand colors, layered from dark roots to lighter tips/highlights.
- `height`: subtle micro-relief for converting to normal/height response.
- `roughness`: per-strand roughness breakup.
- `anisotropy_angle`: grayscale orientation angle for anisotropic/specular hair shaders.
- `opacity`: transparency for the generated hair material, so no-hair areas reveal the skin layers below.
- `mask` / `hair_presence`: the resolved scalp mask after channel export/resizing.
- `length_control`: the resolved length guide used by the generator.
- `density_control`: the resolved density guide used by the generator.

## Known limits

- The plugin does not create physical hair geometry and does not use Painter's internal brush particle engine, because that is not exposed as a stable Python API.
- Automatic layer creation is intentionally conservative because Painter's public layer binding API varies by build. The plugin still keeps the workflow inside Painter by importing generated maps as session resources and selecting them for quick assignment if direct binding is unavailable.
- The included GLSL shader is a starter viewport helper and may need adaptation to the exact channel setup of a production Painter template.
