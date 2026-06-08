"""Substance Hair System Painter plugin package.

Painter can discover a plugin either as a single `.py` file or as a package
folder inside `python/plugins`. Keep lightweight wrapper entry points here so the
folder itself (`substance_hair_system`) starts correctly from Painter's Python
menu while the generator core remains importable outside Painter.
"""


def start_plugin() -> None:
    from substance_hair_system.substance_hair_system import start_plugin as _start_plugin

    _start_plugin()


def close_plugin() -> None:
    from substance_hair_system.substance_hair_system import close_plugin as _close_plugin

    _close_plugin()


__all__ = ["close_plugin", "start_plugin"]
