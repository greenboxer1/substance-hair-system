# Install Substance Hair System for Substance Painter 11.0.1+

## 1. Copy the plugin

Copy this folder:

```text
substance_hair_system/
```

into Painter's Python plugins directory:

```text
C:\Users\<USERNAME>\Documents\Adobe\Adobe Substance 3D Painter\python\plugins\
```

The final Windows path should look like:

```text
C:\Users\<USERNAME>\Documents\Adobe\Adobe Substance 3D Painter\python\plugins\substance_hair_system\
```

Do **not** also copy `substance_hair_system_plugin.py` unless you intentionally want the old legacy loader entry. For Painter 11.0.1 the recommended menu item is the folder plugin: **Python > substance_hair_system**.

## 2. Start the plugin

1. Restart Substance Painter.
2. Open a project.
3. Use **Python > substance_hair_system**.
4. The **Substance Hair System** dock appears.

## 3. Prepare Painter control layers

The plugin is designed to be driven by layers you paint inside Painter.

Recommended channels:

| Control | Suggested channel | What to paint |
| --- | --- | --- |
| Hair presence / mask | `user0` | White where hair exists; black elsewhere |
| Hair length map | `user1` | White = long; dark = short |
| Hair density map | `user2` | White = dense; dark = sparse |
| Flow angle map | `user3` | Optional grayscale direction/orientation |

Create paint/fill layers such as `SHS Presence`, `SHS Length`, `SHS Density`, `SHS Flow` and paint them like regular Painter layers. You can use brush painting, fill layers with masks, polygon fill, generators, or any Painter workflow that writes into the selected User channel.

## 4. Generate and apply

In the dock:

1. Set **Hair presence / mask** to your presence channel, for example `user0`.
2. Set **Hair length map** to your length channel, for example `user1`, or leave procedural.
3. Set **Hair density map** to your density channel, for example `user2`, or leave full.
4. Optionally set **Flow angle map** to `user3`; otherwise procedural crown flow is used.
5. Start at **512** or **1024** resolution while tuning with Auto Update enabled.
6. Click **Generate and apply inside Painter**.

The plugin caches intermediate bitmaps beside the `.spp` project in:

```text
.substance_hair_system_cache/
```

This cache exists only because Painter resources must be imported from files. You should not have to manually export or import those textures.

## 5. If auto layer binding is limited

Painter 11's Python layer-stack API varies by build. If automatic texture binding fails, the plugin still imports/selects these resources:

- basecolor
- height
- roughness
- anisotropy angle
- opacity

Create a Fill Layer above the skin and assign those maps manually. Put `opacity` or `mask` on the hair layer/mask so black/no-hair areas stay transparent and the skin remains visible.
