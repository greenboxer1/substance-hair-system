"""Substance 3D Painter 11 plugin entry point for texture-space scalp hair."""

from __future__ import annotations

import importlib
import importlib.util
import os
from typing import Dict, List, Optional, Sequence, Tuple

import substance_painter.application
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
    shelf = substance_painter.resource.Shelves.user_shelf()
    import_to_shelf = shelf.can_import_resources()

    for name, path in paths.items():
        display_name = f"SHS {name.replace('_', ' ').title()}"
        if import_to_shelf:
            resource = shelf.import_resource(
                path,
                substance_painter.resource.Usage.TEXTURE,
                name=display_name,
                group="Substance Hair System",
            )
        else:
            resource = substance_painter.resource.import_session_resource(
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
    try_message = "Attempted automatic fill-layer setup. Review channels/masks because Painter API support varies by version."
    log.append(try_message)

    stack = substance_painter.textureset.get_active_stack()
    insert_position = getattr(layerstack, "NodeStack", None)
    position = insert_position.Top(stack) if insert_position and hasattr(insert_position, "Top") else stack

    for label in ("basecolor", "height", "roughness", "anisotropy"):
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
        form = QtWidgets.QFormLayout()

        self.mask_path = self._path_row("Scalp mask")
        self.flow_path = self._path_row("Flow map")
        self.output_dir = self._path_row("Output folder", directory=True)
        form.addRow("Mask", self.mask_path)
        form.addRow("Flow / orientation", self.flow_path)
        form.addRow("Output", self.output_dir)

        self.prefix = QtWidgets.QLineEdit("scalp_hair")
        self.resolution = QtWidgets.QComboBox()
        self.resolution.addItems(["512", "1024", "2048", "4096"])
        self.resolution.setCurrentText("2048")
        self.density = self._spin(0.01, 1.0, 0.42, 0.01)
        self.length = self._spin(4.0, 512.0, 96.0, 1.0)
        self.layer_count = QtWidgets.QSpinBox()
        self.layer_count.setRange(1, 12)
        self.layer_count.setValue(5)
        self.width = self._spin(0.25, 8.0, 1.35, 0.05)
        self.height_strength = self._spin(0.0, 1.0, 0.55, 0.01)
        self.flow_strength = self._spin(0.0, 1.0, 1.0, 0.01)
        self.seed = QtWidgets.QSpinBox()
        self.seed.setRange(0, 999999999)
        self.seed.setValue(1337)
        self.import_resources = QtWidgets.QCheckBox("Import generated maps into the user shelf")
        self.import_resources.setChecked(True)
        self.auto_layers = QtWidgets.QCheckBox("Try to create fill layers automatically")
        self.auto_layers.setChecked(False)

        form.addRow("Prefix", self.prefix)
        form.addRow("Resolution", self.resolution)
        form.addRow("Density", self.density)
        form.addRow("Length (px)", self.length)
        form.addRow("Layer count", self.layer_count)
        form.addRow("Strand width", self.width)
        form.addRow("Height", self.height_strength)
        form.addRow("Flow strength", self.flow_strength)
        form.addRow("Seed", self.seed)
        form.addRow("Resources", self.import_resources)
        form.addRow("Layers", self.auto_layers)
        layout.addLayout(form)

        self.generate_button = QtWidgets.QPushButton("Generate scalp hair maps")
        self.generate_button.clicked.connect(self.generate)
        layout.addWidget(self.generate_button)

        self.log = QtWidgets.QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(150)
        layout.addWidget(self.log)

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

    def generate(self) -> None:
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
                seed=int(self.seed.value()),
            )
            mask_path = self._path_text(self.mask_path)
            if mask_path:
                mask = _read_image_grayscale(mask_path, settings.width, settings.height)
            else:
                mask = make_demo_mask(settings.width, settings.height)
                self.log.append("No mask selected; generated a demo oval scalp mask.")

            flow_path = self._path_text(self.flow_path)
            flow = _read_image_flow(flow_path, settings.width, settings.height) if flow_path else None
            maps = generate_hair_maps(mask, settings, flow)
            output = write_generated_maps(self._path_text(self.output_dir), self.prefix.text().strip() or "scalp_hair", settings.width, settings.height, maps)
            for key, path in output.items():
                self.log.append(f"Wrote {key}: {path}")

            imported: List[substance_painter.resource.Resource] = []
            if self.import_resources.isChecked() and substance_painter.project.is_open():
                imported = _import_generated_resources(output)
                self.log.append(f"Imported {len(imported)} generated maps into the user shelf.")
            elif self.import_resources.isChecked():
                self.log.append("Open a Painter project before importing generated maps into the shelf.")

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
