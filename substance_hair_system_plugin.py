"""Loader script for Adobe Substance 3D Painter's Python plugin menu.

Install this file next to the `substance_hair_system/` package inside Painter's
`python/plugins` directory, then enable `substance_hair_system_plugin` from the
Python menu.
"""

from substance_hair_system.substance_hair_system import close_plugin, start_plugin


if __name__ == "__main__":
    start_plugin()
