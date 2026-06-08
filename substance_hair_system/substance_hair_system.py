"""Substance 3D Painter 11 plugin entry point for texture-space scalp hair."""

from __future__ import annotations

import importlib
import importlib.util
import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import substance_painter.application
import substance_painter.export
import substance_painter.project
import substance_painter.resource
import substance_painter.textureset
import substance_painter.ui
from PySide6 import QtCore, QtGui, QtWidgets

from substance_hair_system.hair_maps import HairSettings, generate_hair_maps, make_demo_mask, write_generated_maps

PLUGIN_NAME = "Substance Hair System"
PLUGIN_SHELF = "substance-hair-system"

_PLUGIN_WIDGETS: List[QtWidgets.QWidget] = []
_PLUGIN_ACTIONS: List[QtGui.QAction] = []
_DOCK: Optional["HairSystemDock"] = None


def _project_output_dir() -> str:
    if substance_painter.project.is_open() and substance_painter.project.file_path():
        return os.path.join(os.path.dirname(substance_painter.project.file_path()), "substance_hair_system")
    return os.path.join(os.path.expanduser("~"), "Documents", "SubstanceHairSystem")




DOCUMENT_CHANNELS = [
    "basecolor",
    "opacity",
    "height",
    "roughness",
    "anisotropyangle",
    "user0",
    "user1",
    "user2",
    "user3",
    "user4",
    "user5",
    "user6",
    "user7",
]
CONTROL_NONE = "<none / procedural>"
CONTROL_WHITE = "<white / full>"


def _cache_output_dir() -> str:
    """Stable project-local cache used for Painter resource import/export handoff."""

    if substance_painter.project.is_open() and substance_painter.project.file_path():
        return os.path.join(os.path.dirname(substance_painter.project.file_path()), ".substance_hair_system_cache")
    return os.path.join(os.path.expanduser("~"), "Documents", "SubstanceHairSystem", "cache")


def _active_stack_root_path() -> str:
    stack = substance_painter.textureset.get_active_stack()
    return str(stack)


def _size_log2(resolution: int) -> int:
    return int(round(math.log(max(1, resolution), 2)))


def _export_document_maps(channels: Sequence[str], output_dir: str, resolution: int) -> Dict[str, str]:
    """Export active stack document channels into a project-local cache.

    Painter's Python API exports document maps rather than raw layer pixels, so
    the intended in-Painter workflow is: paint your control layers into dedicated
    channels (for example User0/User1/User2), then let this helper read those
    channels without asking the artist to manually save external images.
    """

    requested = [channel for channel in channels if channel and not channel.startswith("<")]
    if not requested:
        return {}
    os.makedirs(output_dir, exist_ok=True)
    maps = []
    for channel in requested:
        maps.append(
            {
                "fileName": f"shs_input_{channel}",
                "channels": [
                    {
                        "destChannel": "L",
                        "srcChannel": "L",
                        "srcMapType": "documentMap",
                        "srcMapName": channel,
                    }
                ],
                "parameters": {
                    "fileFormat": "png",
                    "bitDepth": "8",
                    "dithering": False,
                    "sizeLog2": _size_log2(resolution),
                    "paddingAlgorithm": "transparent",
                    "dilationDistance": 0,
                },
            }
        )
    config = {
        "exportShaderParams": False,
        "exportPath": output_dir,
        "exportList": [{"rootPath": _active_stack_root_path(), "exportPreset": "SHS Control Inputs"}],
        "exportPresets": [{"name": "SHS Control Inputs", "maps": maps}],
        "defaultExportPreset": "SHS Control Inputs",
        "exportParameters": [{"parameters": {"fileFormat": "png", "bitDepth": "8", "paddingAlgorithm": "transparent", "dilationDistance": 0}}],
    }
    result = substance_painter.export.export_project_textures(config)
    exported: Dict[str, str] = {}
    for paths in result.textures.values():
        for path in paths:
            filename = os.path.splitext(os.path.basename(path))[0]
            for channel in requested:
                if filename.endswith(f"shs_input_{channel}") or f"shs_input_{channel}" in filename:
                    exported[channel] = path
    return exported




def _selected_layer_names() -> List[str]:
    if importlib.util.find_spec("substance_painter.layerstack") is None:
        return []
    layerstack = importlib.import_module("substance_painter.layerstack")
    if not hasattr(layerstack, "get_selected_nodes"):
        return []
    try:
        stack = substance_painter.textureset.get_active_stack()
        nodes = layerstack.get_selected_nodes(stack)
    except Exception:
        return []
    names: List[str] = []
    for node in nodes:
        if hasattr(node, "get_name"):
            names.append(str(node.get_name()))
        elif hasattr(node, "name"):
            names.append(str(node.name()))
        else:
            names.append(str(node))
    return names

def _read_image_grayscale(path: str, target_width: int, target_height: int) -> List[int]:
    image = QtGui.QImage(path)
    if image.isNull():
        raise ValueError(f"Cannot read image: {path}")
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    if image.width() != target_width or image.height() != target_height:
        image = image.scaled(target_width, target_height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)
    values: List[int] = []
    for y in range(image.height()):
        for x in range(image.width()):
            color = QtGui.QColor(image.pixel(x, y))
            values.append(int((color.red() * 0.299) + (color.green() * 0.587) + (color.blue() * 0.114)))
    return values


def _read_image_flow(path: str, target_width: int, target_height: int) -> List[Tuple[int, int]]:
    image = QtGui.QImage(path)
    if image.isNull():
        raise ValueError(f"Cannot read flow image: {path}")
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    if image.width() != target_width or image.height() != target_height:
        image = image.scaled(target_width, target_height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)
    values: List[Tuple[int, int]] = []
    for y in range(image.height()):
        for x in range(image.width()):
            color = QtGui.QColor(image.pixel(x, y))
            values.append((color.red(), color.green()))
    return values


def _import_generated_resources(paths: Dict[str, str]) -> List[substance_painter.resource.Resource]:
    imported: List[substance_painter.resource.Resource] = []

    for name, path in paths.items():
        display_name = f"SHS {name.replace('_', ' ').title()}"
        try:
            resource = substance_painter.resource.import_session_resource(
                path,
                substance_painter.resource.Usage.TEXTURE,
                name=display_name,
                group="Substance Hair System",
            )
        except AttributeError:
            shelf = substance_painter.resource.Shelves.user_shelf()
            resource = shelf.import_resource(
                path,
                substance_painter.resource.Usage.TEXTURE,
                name=display_name,
                group="Substance Hair System",
            )
        imported.append(resource)

    if imported:
        substance_painter.resource.show_resources_in_ui(imported)
    return imported


def _best_effort_create_layer_stack(imported: Sequence[substance_painter.resource.Resource], log: QtWidgets.QTextEdit) -> None:
    """Create a useful layer stack if Painter exposes layerstack in this build.

    Painter's layer-stack Python API changed across recent releases and is still
    more limited than the UI. The generated bitmaps are always the source of
    truth; this helper imports/selects them and uses layerstack calls only when
    available, logging any unsupported operation instead of hiding failures.
    """

    if importlib.util.find_spec("substance_painter.layerstack") is None:
        log.append("Layer stack API is not available in this Painter build; use the imported maps manually.")
        return

    layerstack = importlib.import_module("substance_painter.layerstack")
    if not hasattr(layerstack, "insert_fill"):
        log.append("Layer stack API has no insert_fill(); maps were imported for manual layer setup.")
        return

    resource_by_key = {resource.identifier().name.lower(): resource for resource in imported}
    try_message = "Attempted automatic SHS material setup. Opacity map is imported so no-hair areas stay transparent over the skin layers below."
    log.append(try_message)

    stack = substance_painter.textureset.get_active_stack()
    insert_position = getattr(layerstack, "NodeStack", None)
    position = insert_position.Top(stack) if insert_position and hasattr(insert_position, "Top") else stack

    for label in ("basecolor", "height", "roughness", "anisotropy", "opacity"):
        resource = next((res for key, res in resource_by_key.items() if label in key), None)
        if resource is None:
            continue
        layer = layerstack.insert_fill(position)
        layer.set_name(f"SHS {label.title()}")
        if hasattr(layer, "set_resource"):
            layer.set_resource(resource.identifier())


class HairSystemDock(QtWidgets.QWidget):
    """Dock UI for configuring and generating hair texture maps."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(PLUGIN_NAME)
        self._build_ui()
        self._set_path_text(self.output_dir, _project_output_dir())

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        mode_box = QtWidgets.QGroupBox("Painter layer/channel inputs")
        mode_form = QtWidgets.QFormLayout(mode_box)
        help_label = QtWidgets.QLabel(
            "Paint three control layers inside Painter, enable only one User channel on each layer, "
            "then choose those document channels here. No manual texture export/import is needed."
        )
        help_label.setWordWrap(True)
        mode_form.addRow(help_label)

        self.presence_channel = self._channel_combo(CONTROL_NONE)
        self.length_channel = self._channel_combo(CONTROL_NONE)
        self.density_channel = self._channel_combo(CONTROL_NONE)
        self.flow_angle_channel = self._channel_combo(CONTROL_NONE)
        self.selected_label = QtWidgets.QLabel("Selected layer: <none>")
        self.selected_label.setWordWrap(True)
        self.capture_button = QtWidgets.QPushButton("Read current Painter selection")
        self.capture_button.clicked.connect(self.update_selected_layer_label)
        mode_form.addRow("Hair presence / mask", self.presence_channel)
        mode_form.addRow("Hair length map", self.length_channel)
        mode_form.addRow("Hair density map", self.density_channel)
        mode_form.addRow("Flow angle map", self.flow_angle_channel)
        mode_form.addRow(self.capture_button)
        mode_form.addRow(self.selected_label)
        layout.addWidget(mode_box)

        legacy_box = QtWidgets.QGroupBox("Optional external fallback images")
        legacy_form = QtWidgets.QFormLayout(legacy_box)
        self.mask_path = self._path_row("External scalp mask")
        self.flow_path = self._path_row("External RGB flow map")
        self.output_dir = self._path_row("Cache/output folder", directory=True)
        legacy_form.addRow("External mask", self.mask_path)
        legacy_form.addRow("External RGB flow", self.flow_path)
        legacy_form.addRow("Cache", self.output_dir)
        layout.addWidget(legacy_box)

        form = QtWidgets.QFormLayout()
        self.prefix = QtWidgets.QLineEdit("scalp_hair")
        self.resolution = QtWidgets.QComboBox()
        self.resolution.addItems(["512", "1024", "2048", "4096"])
        self.resolution.setCurrentText("1024")
        self.density = self._spin(0.01, 1.0, 0.42, 0.01)
        self.length = self._spin(4.0, 512.0, 96.0, 1.0)
        self.layer_count = QtWidgets.QSpinBox()
        self.layer_count.setRange(1, 12)
        self.layer_count.setValue(5)
        self.width = self._spin(0.25, 8.0, 1.35, 0.05)
        self.height_strength = self._spin(0.0, 1.0, 0.55, 0.01)
        self.flow_strength = self._spin(0.0, 1.0, 1.0, 0.01)
        self.temple_shortening = self._spin(0.0, 1.0, 0.45, 0.01)
        self.crown_boost = self._spin(0.0, 1.0, 0.35, 0.01)
        self.seed = QtWidgets.QSpinBox()
        self.seed.setRange(0, 999999999)
        self.seed.setValue(1337)
        self.import_resources = QtWidgets.QCheckBox("Import generated maps as session resources")
        self.import_resources.setChecked(True)
        self.auto_layers = QtWidgets.QCheckBox("Create/update SHS fill layer (best effort)")
        self.auto_layers.setChecked(True)
        self.auto_update = QtWidgets.QCheckBox("Auto update after parameter changes")
        self.auto_update.setChecked(True)

        form.addRow("Prefix", self.prefix)
        form.addRow("Preview resolution", self.resolution)
        form.addRow("Global density", self.density)
        form.addRow("Global length (px)", self.length)
        form.addRow("Visual hair strata", self.layer_count)
        form.addRow("Strand width", self.width)
        form.addRow("Height", self.height_strength)
        form.addRow("Flow strength", self.flow_strength)
        form.addRow("Temple shortening", self.temple_shortening)
        form.addRow("Crown length boost", self.crown_boost)
        form.addRow("Seed", self.seed)
        form.addRow("Resources", self.import_resources)
        form.addRow("Material layer", self.auto_layers)
        form.addRow("Realtime", self.auto_update)
        layout.addLayout(form)

        self.generate_button = QtWidgets.QPushButton("Generate and apply inside Painter")
        self.generate_button.clicked.connect(self.generate)
        layout.addWidget(self.generate_button)

        self.log = QtWidgets.QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(150)
        layout.addWidget(self.log)

        self._debounce = QtCore.QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(650)
        self._debounce.timeout.connect(self.generate)
        self._connect_auto_update()

    def _channel_combo(self, default: str) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        combo.addItems([CONTROL_NONE, CONTROL_WHITE] + DOCUMENT_CHANNELS)
        combo.setCurrentText(default)
        return combo

    def _connect_auto_update(self) -> None:
        widgets = [
            self.presence_channel,
            self.length_channel,
            self.density_channel,
            self.flow_angle_channel,
            self.resolution,
            self.density,
            self.length,
            self.layer_count,
            self.width,
            self.height_strength,
            self.flow_strength,
            self.temple_shortening,
            self.crown_boost,
            self.seed,
        ]
        for widget in widgets:
            signal = getattr(widget, "valueChanged", None) or getattr(widget, "currentTextChanged", None)
            if signal:
                signal.connect(self._schedule_generate)

    def _schedule_generate(self) -> None:
        if self.auto_update.isChecked() and substance_painter.project.is_open():
            self._debounce.start()

    def update_selected_layer_label(self) -> None:
        selected = _selected_layer_names()
        self.selected_label.setText("Selected layer: " + (", ".join(selected) if selected else "<none>"))
        if not selected:
            self.log.append("No supported Painter layer is selected. You can still drive SHS from User channels.")

    def _spin(self, minimum: float, maximum: float, value: float, step: float) -> QtWidgets.QDoubleSpinBox:
        widget = QtWidgets.QDoubleSpinBox()
        widget.setRange(minimum, maximum)
        widget.setSingleStep(step)
        widget.setDecimals(3)
        widget.setValue(value)
        return widget

    def _path_row(self, title: str, directory: bool = False) -> QtWidgets.QWidget:
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        edit = QtWidgets.QLineEdit()
        button = QtWidgets.QPushButton("…")
        button.setMaximumWidth(32)

        def browse() -> None:
            if directory:
                value = QtWidgets.QFileDialog.getExistingDirectory(self, title, edit.text() or _project_output_dir())
            else:
                value, _ = QtWidgets.QFileDialog.getOpenFileName(self, title, edit.text(), "Images (*.png *.tga *.tif *.tiff *.jpg *.jpeg *.bmp);;All files (*.*)")
            if value:
                edit.setText(value)

        button.clicked.connect(browse)
        layout.addWidget(edit)
        layout.addWidget(button)
        container.line_edit = edit  # type: ignore[attr-defined]
        return container

    def _path_text(self, container: QtWidgets.QWidget) -> str:
        return container.line_edit.text().strip()  # type: ignore[attr-defined]

    def _set_path_text(self, container: QtWidgets.QWidget, value: str) -> None:
        container.line_edit.setText(value)  # type: ignore[attr-defined]

    def _control_channel(self, combo: QtWidgets.QComboBox) -> str:
        return combo.currentText().strip()

    def _read_internal_controls(self, resolution: int) -> Dict[str, Optional[List[int]]]:
        controls: Dict[str, Optional[List[int]]] = {"presence": None, "length": None, "density": None, "flow_angle": None}
        channel_by_control = {
            "presence": self._control_channel(self.presence_channel),
            "length": self._control_channel(self.length_channel),
            "density": self._control_channel(self.density_channel),
            "flow_angle": self._control_channel(self.flow_angle_channel),
        }
        channels = [channel for channel in channel_by_control.values() if channel not in (CONTROL_NONE, CONTROL_WHITE)]
        exported = _export_document_maps(channels, _cache_output_dir(), resolution) if channels and substance_painter.project.is_open() else {}
        for control_name, channel in channel_by_control.items():
            if channel == CONTROL_WHITE:
                controls[control_name] = [255] * (resolution * resolution)
            elif channel == CONTROL_NONE:
                controls[control_name] = None
            elif channel in exported:
                controls[control_name] = _read_image_grayscale(exported[channel], resolution, resolution)
                self.log.append(f"Read {control_name} from Painter document channel {channel}.")
            else:
                self.log.append(f"Could not export channel {channel} for {control_name}; using procedural/default value.")
        return controls

    def generate(self) -> None:
        if self.generate_button.isEnabled() is False:
            return
        self.generate_button.setEnabled(False)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            resolution = int(self.resolution.currentText())
            settings = HairSettings(
                width=resolution,
                height=resolution,
                density=float(self.density.value()),
                length=float(self.length.value()),
                layer_count=int(self.layer_count.value()),
                strand_width=float(self.width.value()),
                height_strength=float(self.height_strength.value()),
                flow_strength=float(self.flow_strength.value()),
                temple_shortening=float(self.temple_shortening.value()),
                crown_length_boost=float(self.crown_boost.value()),
                seed=int(self.seed.value()),
            )
            controls = self._read_internal_controls(resolution)
            mask_path = self._path_text(self.mask_path)
            if mask_path:
                mask = _read_image_grayscale(mask_path, settings.width, settings.height)
                self.log.append("Using external mask override.")
            elif controls["presence"] is not None:
                mask = controls["presence"] or [0] * (settings.width * settings.height)
            else:
                mask = make_demo_mask(settings.width, settings.height)
                self.log.append("No Painter presence channel selected; generated a demo oval scalp mask.")

            flow_path = self._path_text(self.flow_path)
            flow = _read_image_flow(flow_path, settings.width, settings.height) if flow_path else None
            maps = generate_hair_maps(
                mask,
                settings,
                flow,
                length_map=controls["length"],
                density_map=controls["density"],
                presence_map=controls["presence"],
                flow_angle_map=controls["flow_angle"],
            )
            output_dir = self._path_text(self.output_dir) or _cache_output_dir()
            output = write_generated_maps(output_dir, self.prefix.text().strip() or "scalp_hair", settings.width, settings.height, maps)
            for key, path in output.items():
                self.log.append(f"Cached {key}: {path}")

            imported: List[substance_painter.resource.Resource] = []
            if self.import_resources.isChecked() and substance_painter.project.is_open():
                imported = _import_generated_resources(output)
                self.log.append(f"Imported {len(imported)} generated maps as Painter resources.")
            elif self.import_resources.isChecked():
                self.log.append("Open a Painter project before importing generated maps.")

            if self.auto_layers.isChecked() and imported:
                _best_effort_create_layer_stack(imported, self.log)
        except Exception as error:
            self.log.append(f"ERROR: {error}")
            QtWidgets.QMessageBox.critical(self, PLUGIN_NAME, str(error))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.generate_button.setEnabled(True)


def _show_dock() -> None:
    global _DOCK
    if _DOCK is None:
        _DOCK = HairSystemDock()
        substance_painter.ui.add_dock_widget(_DOCK)
        _PLUGIN_WIDGETS.append(_DOCK)
    _DOCK.show()
    _DOCK.raise_()


def start_plugin() -> None:
    action = QtGui.QAction(PLUGIN_NAME, triggered=_show_dock)
    substance_painter.ui.add_action(substance_painter.ui.ApplicationMenu.Window, action)
    _PLUGIN_ACTIONS.append(action)
    _show_dock()


def close_plugin() -> None:
    global _DOCK
    for action in _PLUGIN_ACTIONS:
        substance_painter.ui.delete_ui_element(action)
    for widget in _PLUGIN_WIDGETS:
        substance_painter.ui.delete_ui_element(widget)
    _PLUGIN_ACTIONS.clear()
    _PLUGIN_WIDGETS.clear()
    _DOCK = None


if __name__ == "__main__":
    start_plugin()
