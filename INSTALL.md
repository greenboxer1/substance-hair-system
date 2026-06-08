# Installation guide

This plugin targets **Adobe Substance 3D Painter 11.x / current Qt6-based Painter builds**.
Painter 10.1 and newer use **PySide6** for Python plugin UI, so the plugin intentionally imports `PySide6` and creates menu actions with `QtGui.QAction`.

## Files to install

Copy this repository folder as-is:

```text
substance_hair_system/
```

Do **not** copy only `hair_maps.py`: Painter discovers the package folder first, and `substance_hair_system/__init__.py` exposes the required `start_plugin()` / `close_plugin()` entry points.

`substance_hair_system_plugin.py` is kept only as a legacy single-file loader. Do not copy it together with the folder unless you intentionally want two entries in Painter's Python menu.

## Standard install location

Create the `python/plugins` folder if it does not already exist, then copy the files above into it.

### Windows

```text
C:\Users\<USERNAME>\Documents\Adobe\Adobe Substance 3D Painter\python\plugins\
```

Expected result:

```text
C:\Users\<USERNAME>\Documents\Adobe\Adobe Substance 3D Painter\python\plugins\substance_hair_system\
```

### macOS

```text
/Users/<USERNAME>/Documents/Adobe/Adobe Substance 3D Painter/python/plugins/
```

Expected result:

```text
/Users/<USERNAME>/Documents/Adobe/Adobe Substance 3D Painter/python/plugins/substance_hair_system/
```

### Linux

```text
/home/<USERNAME>/Documents/Adobe/Adobe Substance 3D Painter/python/plugins/
```

Expected result:

```text
/home/<USERNAME>/Documents/Adobe/Adobe Substance 3D Painter/python/plugins/substance_hair_system/
```

## Enabling the plugin in Painter

1. Restart Substance 3D Painter after copying the files.
2. Open the top menu **Python**.
3. Click **substance_hair_system** to enable it.
4. The dock **Substance Hair System** should appear. If it is hidden, open **Window > Substance Hair System**.

## Optional external-plugin install

Painter can also load plugins from a custom root directory through `SUBSTANCE_PAINTER_PLUGINS_PATH`.
For that mode, create the required external-plugin structure:

```text
<MyPainterPluginRoot>/
  plugins/
    substance_hair_system/
  startup/
  modules/
```

Then set `SUBSTANCE_PAINTER_PLUGINS_PATH` to `<MyPainterPluginRoot>` before launching Painter.

## Installing the viewport shader

The plugin generates maps without requiring the shader, but the included shader is useful for previewing orientation-driven anisotropy.

1. Copy or drag this file into Painter's Assets/Shelf shader area:

   ```text
   substance_hair_system/shaders/scalp_hair_orientation.glsl
   ```

2. Assign it to the project material.
3. Put the generated `*_anisotropy_angle.tga` map into an **Anisotropy Angle** channel or adapt the shader/channel setup to your project template.

## First run checklist

1. Open a Painter project.
2. Paint/export a white-on-black scalp mask at the target texture size.
3. Optional: paint/export a red/green flow map for hair direction.
4. In **Substance Hair System**, choose the mask, optional flow map, output folder, density, length, layer count, and seed.
5. Click **Generate scalp hair maps**.
6. Use the generated files:

   ```text
   <prefix>_basecolor.tga
   <prefix>_height.tga
   <prefix>_roughness.tga
   <prefix>_anisotropy_angle.tga
   <prefix>_mask.tga
   ```

## Troubleshooting

- **Plugin is not visible in the Python menu**: verify that the `substance_hair_system` folder is directly inside `python/plugins`, not nested one level too deep.
- **Two plugin entries are visible**: remove `substance_hair_system_plugin.py` if you also installed the `substance_hair_system` folder. The folder is the recommended Painter 11 install.
- **Import error for PySide6**: update Painter. Qt6/PySide6 is expected for Painter 10.1+ and Painter 11.x.
- **Generated maps appear but no layers are created**: this is expected on some Painter builds. The plugin always writes/imports maps; automatic layer creation is best-effort because layer-stack scripting support varies by version.
- **Resources do not import into the shelf**: the plugin falls back to session import when the user shelf is not writable. You can also manually import the generated TGA files through Painter's import dialog.
