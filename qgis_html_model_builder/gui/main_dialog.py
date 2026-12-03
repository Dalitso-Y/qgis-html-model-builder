"""HTML model builder configuration dialog for QGIS 4 / Qt6."""
import json
import pathlib
import re
import traceback

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QSpinBox, QDoubleSpinBox, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QScrollArea, QGroupBox,
)
from qgis.core import (QgsCoordinateTransform, QgsProject, QgsRasterLayer,
                       QgsVectorLayer, QgsWkbTypes, Qgis)
from ..core.exporter import export_scene


class ModelBuilderDialog(QDialog):
    """The inputs are loaded QGIS project layers. No external Python GUI dependencies."""

    def __init__(self, iface):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self._canvas_extent = None
        self._canvas_crs = None
        self._exporting = False
        self.setWindowTitle('HTML model builder - 0.3.1')
        self.resize(780, 850)
        # Use the native system font; no bundled font is required.
        self.setFont(QFont('Segoe UI', 9))
        self.setStyleSheet('QPushButton { padding: 5px 9px; }')
        root = QVBoxLayout(self)
        self.parameters = QWidget()
        self.sections = QVBoxLayout(self.parameters)
        scroll = QScrollArea()
        self.scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.parameters)
        root.addWidget(scroll)
        def section(title, widget):
            box = QGroupBox(title)
            box_layout = QVBoxLayout(box)
            box_layout.addWidget(widget)
            self.sections.addWidget(box)
            box.setMinimumWidth(0)


        self.input_tab = QWidget()
        input_layout = QVBoxLayout(self.input_tab)
        self.layer_table = QTableWidget(0, 6)
        self.layer_table.setHorizontalHeaderLabels([
            'Use', 'QGIS layer', 'Type', 'Display label', 'Symbol colour', 'Boundary line type'
        ])
        header = self.layer_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(4, 126)
        self.layer_table.verticalHeader().setVisible(False)
        self.layer_table.setAlternatingRowColors(True)
        self.layer_table.setMinimumWidth(0)
        input_layout.addWidget(self.layer_table)
        btnrow = QHBoxLayout()
        refresh = QPushButton('Refresh layers')
        refresh.clicked.connect(self.refresh_layers)
        btnrow.addWidget(refresh)
        btnrow.addStretch()
        input_layout.addLayout(btnrow)
        section('2. Overlay layers (optional)', self.input_tab)
        self.layer_table.setMinimumHeight(210)

        self.extent_tab = QWidget()
        extent_layout = QFormLayout(self.extent_tab)
        extent_layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        extent_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.terrain_combo = QComboBox()
        self.terrain_combo.currentIndexChanged.connect(self.update_fields)
        hint = QLabel('Select a DEM or numeric contour layer. Terrain CRS and elevation values must use metres. Other rasters are not exported as imagery.')
        hint.setWordWrap(True)
        extent_layout.addRow(hint)
        extent_layout.addRow('Terrain source:', self.terrain_combo)
        self.elev = QComboBox()
        extent_layout.addRow('Elevation field / DEM band:', self.elev)
        self.extent_mode = QComboBox()
        self.extent_mode.addItem('Terrain layer extent', 'terrain')
        self.extent_mode.addItem('Current map window', 'canvas')
        self.extent_mode.addItem('Captured map window', 'captured')
        self.extent_mode.addItem('Boundary layer extent', 'boundary')
        extent_layout.addRow('Visualization extent:', self.extent_mode)
        self.boundary_combo = QComboBox()
        extent_layout.addRow('Boundary layer:', self.boundary_combo)
        self.boundary_help = QLabel('Uses the rectangular extent of a polygon or raster layer, limited to terrain coverage.')
        self.boundary_help.setWordWrap(True)
        extent_layout.addRow('', self.boundary_help)
        self.extent_mode.currentIndexChanged.connect(self.update_extent_controls)
        capture_row = QHBoxLayout()
        capture = QPushButton('Capture current map window')
        capture.clicked.connect(self.capture_canvas_extent)
        capture_row.addWidget(capture)
        self.capture_label = QLabel('No extent captured')
        capture_row.addWidget(self.capture_label, 1)
        extent_layout.addRow('', capture_row)
        self.res = QSpinBox()
        self.res.setRange(30, 240)
        self.res.setValue(120)
        self.res.setToolTip('Number of horizontal terrain samples; higher values add detail and increase file size and export time.')
        extent_layout.addRow('Mesh samples:', self.res)
        self.mesh_help = QLabel('Higher = finer terrain mesh, larger file and slower rendering.')
        self.mesh_help.setWordWrap(True)
        extent_layout.addRow('', self.mesh_help)
        self.fill_nodata = QCheckBox('Replace DEM NoData with a fixed elevation')
        self.nodata_value = QDoubleSpinBox()
        self.nodata_value.setRange(-1_000_000_000, 1_000_000_000)
        self.nodata_value.setDecimals(3)
        self.nodata_value.setSuffix(' m')
        self.nodata_value.setToolTip('Applied only to missing samples in the exported DEM mesh. Source data are unchanged.')
        self.fill_nodata.toggled.connect(self.update_nodata_controls)
        extent_layout.addRow(self.fill_nodata)
        extent_layout.addRow('NoData replacement elevation:', self.nodata_value)
        self.exag = QDoubleSpinBox()
        self.exag.setRange(0.2, 8.0)
        self.exag.setSingleStep(0.25)
        self.exag.setValue(1.0)
        self.exag.setToolTip('Visual-only vertical exaggeration. 1x is natural relief; larger values amplify height differences.')
        extent_layout.addRow('Visual exaggeration:', self.exag)
        self.exag_help = QLabel('1x = actual relief. Larger values emphasise elevation differences without changing source data.')
        self.exag_help.setWordWrap(True)
        extent_layout.addRow('', self.exag_help)
        section('1. Terrain and area', self.extent_tab)
        self.sections.insertWidget(0, self.extent_tab.parentWidget())

        self.layout_tab = QWidget()
        layout = QVBoxLayout(self.layout_tab)
        brand_form = QFormLayout()
        self.title = QLineEdit('Interactive 3D GIS Visualization')
        self.subtitle = QLineEdit('GIS project overview')
        self.theme = QComboBox()
        self.theme.addItems(['light', 'dark'])
        brand_form.addRow('Heading:', self.title)
        brand_form.addRow('Subtitle:', self.subtitle)
        brand_form.addRow('Theme:', self.theme)
        layout.addLayout(brand_form)
        layout.addWidget(QLabel('Project metrics'))
        self.metrics_table = QTableWidget(0, 6)
        self.metrics_table.setHorizontalHeaderLabels(['Title', 'Source', 'Layer', 'Field', 'Calculation', 'Manual value'])
        self.metrics_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.metrics_table.verticalHeader().setVisible(False)
        self.metrics_table.verticalHeader().setDefaultSectionSize(31)
        self.metrics_table.setMinimumHeight(190)
        layout.addWidget(self.metrics_table)
        metric_buttons = QHBoxLayout()
        add_calculated = QPushButton('Add calculated metric')
        add_calculated.clicked.connect(lambda: self.add_metric('calculated'))
        add_manual = QPushButton('Add manual metric')
        add_manual.clicked.connect(lambda: self.add_metric('manual'))
        remove = QPushButton('Remove selected')
        remove.clicked.connect(self.remove_metric)
        for control in (add_calculated, add_manual, remove):
            metric_buttons.addWidget(control)
        metric_buttons.addStretch()
        layout.addLayout(metric_buttons)
        section('3. Viewer heading and metrics (optional)', self.layout_tab)

        self.export_tab = QWidget()
        export_layout = QVBoxLayout(self.export_tab)
        folder_row = QHBoxLayout()
        self.folder = QLineEdit()
        browse = QPushButton('Browse...')
        browse.clicked.connect(self.choose_dir)
        folder_row.addWidget(self.folder)
        folder_row.addWidget(browse)
        export_layout.addWidget(QLabel('HTML file - includes the viewer, styles and scene data'))
        export_layout.addLayout(folder_row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        export_layout.addWidget(self.progress)
        export_layout.addWidget(QLabel('Processing log'))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        export_layout.addWidget(self.log)
        exp = QPushButton('Build offline HTML')
        self.export_button = exp
        exp.clicked.connect(self.export)
        export_layout.addWidget(exp)
        section('4. Export', self.export_tab)

        footer = QHBoxLayout()
        save = QPushButton('Save profile')
        load = QPushButton('Load profile')
        close = QPushButton('Close')
        save.clicked.connect(self.save_profile)
        load.clicked.connect(self.load_profile)
        close.clicked.connect(self.close)
        footer.addStretch()
        for control in (save, load, close):
            footer.addWidget(control)
        root.addLayout(footer)
        self.reset_defaults()

    @staticmethod
    def _geom_type(layer):
        if isinstance(layer, QgsRasterLayer):
            return 'raster'
        gt = QgsWkbTypes.geometryType(layer.wkbType())
        if gt == Qgis.GeometryType.Point:
            return 'point'
        if gt == Qgis.GeometryType.Line:
            return 'line'
        if gt == Qgis.GeometryType.Polygon:
            return 'polygon'
        return 'unknown'

    @staticmethod
    def _row_checkbox(checked):
        # Compact cell removes QTableWidget's default inset around checkboxes.
        container = QWidget()
        h = QHBoxLayout(container)
        h.setContentsMargins(3, 0, 0, 0)
        h.setSpacing(0)
        checkbox = QCheckBox()
        checkbox.setChecked(bool(checked))
        h.addWidget(checkbox)
        h.addStretch()
        return container, checkbox

    @staticmethod
    def _colour_button(hex_color):
        button = QPushButton()
        button.setProperty('selectedColor', hex_color)
        button.setMinimumWidth(95)
        ModelBuilderDialog._refresh_colour_button(button)
        return button

    @staticmethod
    def _refresh_colour_button(button):
        color = button.property('selectedColor') or '#256994'
        button.setText('')
        button.setStyleSheet('QPushButton { background-color: %s; border: 1px solid #89969e; '
                             'border-radius: 4px; padding: 4px; }' % color)
        button.setToolTip('Click to select colour')
        button.setAccessibleName('Select symbol colour')

    def _table_style(self, index):
        widget = self.layer_table.cellWidget(index, 4)
        return str(widget.property('selectedColor')) if widget else '#256994'

    def _table_check(self, index):
        container = self.layer_table.cellWidget(index, 0)
        if container:
            return container.findChild(QCheckBox)
        return None

    def refresh_layers(self):
        old = {}
        for i in range(self.layer_table.rowCount()):
            item = self.layer_table.item(i, 1)
            if not item:
                continue
            lid = item.data(Qt.ItemDataRole.UserRole)
            old[lid] = (
                self._table_check(i).isChecked(), self.layer_table.item(i, 3).text(),
                self._table_style(i), self.layer_table.cellWidget(i, 5).currentText()
            )
        boundary_id = self.boundary_combo.currentData()
        self.boundary_combo.clear()
        self.boundary_combo.addItem('Select a boundary layer', None)
        terrain_id = self.terrain_combo.currentData()
        ls = [layer for layer in QgsProject.instance().mapLayers().values()
              if isinstance(layer, (QgsVectorLayer, QgsRasterLayer)) and layer.isValid()]
        ls.sort(key=lambda item: item.name().lower())
        self.layer_table.setRowCount(len(ls))
        self.terrain_combo.blockSignals(True)
        self.terrain_combo.clear()
        for i, layer in enumerate(ls):
            dtype = self._geom_type(layer)
            if dtype in ('raster', 'polygon'):
                self.boundary_combo.addItem(layer.name(), layer.id())
            current = old.get(layer.id())
            container, check = self._row_checkbox(current[0] if current else dtype != 'raster')
            self.layer_table.setCellWidget(i, 0, container)
            layer_item = QTableWidgetItem(layer.name())
            layer_item.setData(Qt.ItemDataRole.UserRole, layer.id())
            layer_item.setFlags(layer_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.layer_table.setItem(i, 1, layer_item)
            self.layer_table.setItem(i, 2, QTableWidgetItem(dtype.capitalize()))
            self.layer_table.setItem(i, 3, QTableWidgetItem(current[1] if current else layer.name()))
            col = current[2] if current else ('#C24131' if 'boundary' in layer.name().lower() else '#146C94')
            button = self._colour_button(col)
            button.clicked.connect(lambda _=False, b=button: self.choose_colour(b))
            self.layer_table.setCellWidget(i, 4, button)
            combo = QComboBox()
            if dtype == 'point':
                combo.addItems(['circle', 'diamond'])
            elif dtype in ('line', 'polygon'):
                combo.addItems(['solid', 'dashed', 'dotted'])
            else:
                combo.addItem('N/A')
                combo.setEnabled(False)
            if current and current[3] in [combo.itemText(j) for j in range(combo.count())]:
                combo.setCurrentText(current[3])
            self.layer_table.setCellWidget(i, 5, combo)
            self.layer_table.setRowHeight(i, 31)
            if dtype == 'raster':
                check.setChecked(False)
                check.setEnabled(False)
            if dtype == 'raster' or dtype == 'line':
                self.terrain_combo.addItem(layer.name(), layer.id())
        self.terrain_combo.blockSignals(False)
        if terrain_id:
            i = self.terrain_combo.findData(terrain_id)
            if i >= 0:
                self.terrain_combo.setCurrentIndex(i)
        boundary_index = self.boundary_combo.findData(boundary_id)
        self.boundary_combo.setCurrentIndex(max(0, boundary_index))
        self.update_fields()
        self.update_extent_controls()
        # Keep user-entered metric rows; refresh their layer choices separately.
        for row in range(self.metrics_table.rowCount()):
            combo = self.metrics_table.cellWidget(row, 2)
            if combo:
                old_id = combo.currentData()
                self._populate_metric_layers(combo, old_id)

    def update_fields(self, *_):
        old = self.elev.currentData()
        self.elev.clear()
        lid = self.terrain_combo.currentData()
        layer = QgsProject.instance().mapLayer(lid) if lid else None
        if isinstance(layer, QgsRasterLayer):
            for band in range(1, layer.bandCount() + 1):
                label = layer.bandName(band) or 'Band %d' % band
                self.elev.addItem('%d: %s' % (band, label), band)
        elif isinstance(layer, QgsVectorLayer):
            for field in layer.fields():
                if field.isNumeric():
                    self.elev.addItem(field.name(), field.name())
            for preferred in ('ELEV', 'elev', 'elevation', 'Z', 'z', 'height'):
                i = self.elev.findData(preferred)
                if i >= 0:
                    self.elev.setCurrentIndex(i)
                    break
        if old is not None:
            i = self.elev.findData(old)
            if i >= 0:
                self.elev.setCurrentIndex(i)

        self.update_nodata_controls()

    def update_nodata_controls(self, *_):
        lid = self.terrain_combo.currentData()
        layer = QgsProject.instance().mapLayer(lid) if lid else None
        raster = isinstance(layer, QgsRasterLayer)
        self.fill_nodata.setEnabled(raster)
        self.nodata_value.setEnabled(raster and self.fill_nodata.isChecked())

    def update_extent_controls(self, *_):
        boundary = self.extent_mode.currentData() == 'boundary'
        self.boundary_combo.setEnabled(boundary)
        self.boundary_help.setEnabled(boundary)

    @staticmethod
    def default_output_path():
        project = QgsProject.instance()
        # Prefer the saved project filename; titles may be descriptive sentences.
        name = project.baseName() or project.title().strip()
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip().rstrip('. ')
        if not name:
            name = 'Untitled_Project'
        if name.split('.')[0].upper() in ('CON', 'PRN', 'AUX', 'NUL',
                *('COM%d' % i for i in range(1, 10)), *('LPT%d' % i for i in range(1, 10))):
            name = '_' + name
        directory = pathlib.Path(project.absolutePath()) if project.absolutePath() else pathlib.Path.home()
        if not directory.is_dir():
            directory = pathlib.Path.home()
        return directory / (name + '.html')

    def reset_defaults(self):
        self._canvas_extent = None
        self._canvas_crs = None
        self.capture_label.setText('No extent captured')
        self.extent_mode.setCurrentIndex(0)
        self.res.setValue(120)
        self.exag.setValue(1.0)
        self.fill_nodata.setChecked(False)
        self.nodata_value.setValue(0)
        self.title.setText('Interactive 3D GIS Visualization')
        self.subtitle.setText('GIS project overview')
        self.theme.setCurrentIndex(0)
        self.metrics_table.setRowCount(0)
        self.layer_table.setRowCount(0)
        self.terrain_combo.clear()
        self.elev.clear()
        self.boundary_combo.clear()
        self.folder.setText(str(self.default_output_path()))
        self.progress.setValue(0)
        self.log.clear()
        self.parameters.setEnabled(True)
        self.export_button.setEnabled(True)
        self.refresh_layers()
        self.scroll.verticalScrollBar().setValue(0)
        self.scroll.horizontalScrollBar().setValue(0)

    def done(self, result):
        if self._exporting:
            return
        self.reset_defaults()
        super().done(result)

    def reject(self):
        self.done(QDialog.DialogCode.Rejected)

    def closeEvent(self, event):
        if self._exporting:
            event.ignore()
        else:
            super().closeEvent(event)

    def capture_canvas_extent(self):
        canvas = self.iface.mapCanvas()
        rect = canvas.extent()
        if rect.isEmpty():
            QMessageBox.warning(self, 'Extent', 'The map canvas has no valid visible extent.')
            return
        self._canvas_extent = [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()]
        self._canvas_crs = canvas.mapSettings().destinationCrs().authid()
        self.capture_label.setText('Captured visible map area')
        self.extent_mode.setCurrentIndex(self.extent_mode.findData('captured'))

    def _selected_extent(self, terrain_layer):
        mode = self.extent_mode.currentData()
        if mode in ('terrain', 'boundary'):
            return None
        if mode == 'captured':
            if not self._canvas_extent:
                raise ValueError('Capture the visible map extent first.')
            bounds = self._canvas_extent
            src_crs = QgsProject.instance().crs()
            # The captured CRS may differ from current project CRS.
            from qgis.core import QgsCoordinateReferenceSystem, QgsRectangle
            src_crs = QgsCoordinateReferenceSystem(self._canvas_crs)
        else:
            canvas = self.iface.mapCanvas()
            rect = canvas.extent()
            bounds = [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()]
            src_crs = canvas.mapSettings().destinationCrs()
        from qgis.core import QgsRectangle
        rect = QgsRectangle(*bounds)
        if src_crs != terrain_layer.crs():
            transform = QgsCoordinateTransform(src_crs, terrain_layer.crs(), QgsProject.instance())
            rect = transform.transformBoundingBox(rect)
        return [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()]

    def choose_colour(self, button):
        current = QColor(button.property('selectedColor') or '#256994')
        color = QColorDialog.getColor(current, self, 'Select symbol colour')
        if color.isValid():
            button.setProperty('selectedColor', color.name().upper())
            self._refresh_colour_button(button)

    def choose_dir(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save offline HTML', self.folder.text(), 'HTML (*.html)')
        if path:
            self.folder.setText(path if path.lower().endswith(('.html', '.htm')) else path + '.html')

    def _populate_metric_layers(self, combo, selected_id=None):
        combo.blockSignals(True)
        combo.clear()
        layers = [l for l in QgsProject.instance().mapLayers().values()
                  if isinstance(l, QgsVectorLayer) and l.isValid()]
        for layer in sorted(layers, key=lambda obj: obj.name().lower()):
            combo.addItem(layer.name(), layer.id())
        if selected_id:
            index = combo.findData(selected_id)
            if index >= 0:
                combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def _populate_metric_fields(self, row, selected=None):
        layer_combo = self.metrics_table.cellWidget(row, 2)
        field_combo = self.metrics_table.cellWidget(row, 3)
        op_combo = self.metrics_table.cellWidget(row, 4)
        if not layer_combo or not field_combo:
            return
        selected = field_combo.currentData() if selected is None else selected
        lid = layer_combo.currentData()
        layer = QgsProject.instance().mapLayer(lid) if lid else None
        field_combo.clear()
        field_combo.addItem('(none)', '')
        if isinstance(layer, QgsVectorLayer):
            for field in layer.fields():
                field_combo.addItem(field.name(), field.name())
        idx = field_combo.findData(selected)
        if idx >= 0:
            field_combo.setCurrentIndex(idx)
        self._metric_mode_changed(row)

    def _metric_mode_changed(self, row):
        mode_combo = self.metrics_table.cellWidget(row, 1)
        if not mode_combo:
            return
        calculated = mode_combo.currentData() == 'calculated'
        for column in (2, 3, 4):
            widget = self.metrics_table.cellWidget(row, column)
            if widget:
                widget.setEnabled(calculated)
        field = self.metrics_table.cellWidget(row, 3)
        operation = self.metrics_table.cellWidget(row, 4)
        if field and operation:
            field.setEnabled(calculated and operation.currentData() != 'count')
        val = self.metrics_table.cellWidget(row, 5)
        if val:
            val.setEnabled(not calculated)

    def add_metric(self, mode='calculated', data=None):
        data = data or {}
        row = self.metrics_table.rowCount()
        self.metrics_table.insertRow(row)
        self.metrics_table.setRowHeight(row, 32)
        name = QLineEdit(str(data.get('label', 'Feature count' if mode == 'calculated' else 'Custom metric')))
        self.metrics_table.setCellWidget(row, 0, name)
        modes = QComboBox()
        modes.addItem('Calculated', 'calculated')
        modes.addItem('Manual', 'manual')
        mode = data.get('mode', mode)
        modes.setCurrentIndex(max(0, modes.findData(mode)))
        self.metrics_table.setCellWidget(row, 1, modes)
        source = QComboBox()
        self._populate_metric_layers(source, data.get('layer_id'))
        self.metrics_table.setCellWidget(row, 2, source)
        field = QComboBox()
        self.metrics_table.setCellWidget(row, 3, field)
        agg = QComboBox()
        for label, value in [('Count', 'count'), ('Sum', 'sum'), ('Average', 'avg'),
                             ('Minimum', 'min'), ('Maximum', 'max')]:
            agg.addItem(label, value)
        idx = agg.findData(data.get('aggregate', 'count'))
        if idx >= 0:
            agg.setCurrentIndex(idx)
        self.metrics_table.setCellWidget(row, 4, agg)
        value = QLineEdit(str(data.get('value', '')))
        self.metrics_table.setCellWidget(row, 5, value)
        self._populate_metric_fields(row, data.get('field', ''))
        agg.currentIndexChanged.connect(lambda _, r=row: self._metric_mode_changed(r))
        source.currentIndexChanged.connect(lambda _, r=row: self._populate_metric_fields(r))
        modes.currentIndexChanged.connect(lambda _, r=row: self._metric_mode_changed(r))
        self._metric_mode_changed(row)

    def remove_metric(self):
        row = self.metrics_table.currentRow()
        if row >= 0:
            self.metrics_table.removeRow(row)
            # Reconnect indexed callbacks to avoid stale row positions after removal.
            data = self._metric_settings()
            self.metrics_table.setRowCount(0)
            for item in data:
                self.add_metric(item.get('mode', 'manual'), item)

    def _metric_settings(self):
        result = []
        for r in range(self.metrics_table.rowCount()):
            result.append({
                'label': self.metrics_table.cellWidget(r, 0).text().strip(),
                'mode': self.metrics_table.cellWidget(r, 1).currentData(),
                'layer_id': self.metrics_table.cellWidget(r, 2).currentData(),
                'field': self.metrics_table.cellWidget(r, 3).currentData(),
                'aggregate': self.metrics_table.cellWidget(r, 4).currentData(),
                'value': self.metrics_table.cellWidget(r, 5).text(),
            })
        return result

    def settings(self):
        result = []
        for i in range(self.layer_table.rowCount()):
            lid = self.layer_table.item(i, 1).data(Qt.ItemDataRole.UserRole)
            layer = QgsProject.instance().mapLayer(lid)
            check = self._table_check(i)
            if not layer or not check or not check.isChecked():
                continue
            label = ''
            if isinstance(layer, QgsVectorLayer):
                label = next((field for field in ('Name', 'name', 'hole_id', 'id')
                              if field in layer.fields().names()), '')
            result.append((layer, {
                'name': self.layer_table.item(i, 3).text().strip() or layer.name(),
                'color': self._table_style(i),
                'symbol': self.layer_table.cellWidget(i, 5).currentText(),
                'label': label, 'offset': 3,
            }))
        cfg = {
            'title': self.title.text().strip(),
            'subtitle': self.subtitle.text().strip(),
            'theme': self.theme.currentText(),
            'resolution': self.res.value(),
            'exaggeration': self.exag.value(),
            'elevation_field': self.elev.currentData(),
            'metrics': self._metric_settings(),
            'boundary_layer_id': self.boundary_combo.currentData() if self.extent_mode.currentData() == 'boundary' else None,
            'nodata_value': self.nodata_value.value() if self.fill_nodata.isEnabled() and self.fill_nodata.isChecked() else None,
        }
        return result, cfg

    def export(self):
        if self._exporting:
            return
        lid = self.terrain_combo.currentData()
        terrain_layer = QgsProject.instance().mapLayer(lid) if lid else None
        if not terrain_layer:
            QMessageBox.warning(self, 'Missing terrain', 'Select a DEM or contour layer.')
            return
        items, cfg = self.settings()
        if self.extent_mode.currentData() == 'boundary' and not cfg['boundary_layer_id']:
            QMessageBox.warning(self, 'Boundary', 'Select a polygon or raster boundary layer.')
            return
        if self.elev.currentData() is None:
            QMessageBox.warning(self, 'Elevation', 'Select a numeric elevation field or DEM band.')
            return
        output = pathlib.Path(self.folder.text().strip()).expanduser()
        if not self.folder.text().strip() or output.suffix.lower() not in ('.html', '.htm') or not output.parent.is_dir():
            QMessageBox.warning(self, 'Output', 'Choose an HTML filename in an existing folder.')
            return
        if output.exists() and QMessageBox.question(self, 'Replace HTML?', str(output),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._exporting = True
        self.parameters.setEnabled(False)
        self.export_button.setEnabled(False)
        self.progress.setValue(10)
        self.log.append('Reading input data...')
        # Processing stays on the GUI thread because QGIS project layers are live objects.
        try:
            cfg['extent_bounds'] = self._selected_extent(terrain_layer)
            path = export_scene(terrain_layer, items, cfg, self.folder.text().strip())
            self.progress.setValue(100)
            self.log.append('Saved: ' + path)
            QMessageBox.information(self, 'Export complete', 'Saved to:\n' + path)
        except Exception as e:
            self.progress.setValue(0)
            self.log.append(traceback.format_exc())
            QMessageBox.critical(self, 'Export failed', str(e))
        finally:
            self._exporting = False
            self.parameters.setEnabled(True)
            self.export_button.setEnabled(True)

    def save_profile(self):
        filename, _ = QFileDialog.getSaveFileName(self, 'Save profile', '', 'JSON (*.json)')
        if not filename:
            return
        data = {
            'title': self.title.text(), 'subtitle': self.subtitle.text(),
            'theme': self.theme.currentText(), 'resolution': self.res.value(),
            'exaggeration': self.exag.value(), 'terrain_id': self.terrain_combo.currentData(),
            'elev': self.elev.currentData(), 'extent_mode': self.extent_mode.currentData(),
            'captured_extent': self._canvas_extent, 'captured_crs': self._canvas_crs,
            'output': self.folder.text(),
            'boundary_layer_id': self.boundary_combo.currentData(),
            'fill_nodata': self.fill_nodata.isChecked(),
            'nodata_value': self.nodata_value.value(),
            'metrics': self._metric_settings(), 'rows': [],
        }
        for i in range(self.layer_table.rowCount()):
            data['rows'].append([
                self.layer_table.item(i, 1).data(Qt.ItemDataRole.UserRole),
                self._table_check(i).isChecked(), self.layer_table.item(i, 3).text(),
                self._table_style(i), self.layer_table.cellWidget(i, 5).currentText()
            ])
        pathlib.Path(filename).write_text(json.dumps(data, indent=2), encoding='utf-8')

    def load_profile(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Load profile', '', 'JSON (*.json)')
        if not filename:
            return
        try:
            data = json.loads(pathlib.Path(filename).read_text(encoding='utf-8'))
            self.refresh_layers()
            self.folder.setText(str(data.get('output', self.folder.text())))
            self.title.setText(str(data.get('title', '')))
            self.subtitle.setText(str(data.get('subtitle', '')))
            self.theme.setCurrentText(data.get('theme', 'light'))
            self.res.setValue(int(data.get('resolution', 120)))
            self.exag.setValue(float(data.get('exaggeration', 1.0)))
            idx = self.terrain_combo.findData(data.get('terrain_id'))
            if idx >= 0:
                self.terrain_combo.setCurrentIndex(idx)
            idx = self.elev.findData(data.get('elev'))
            if idx >= 0:
                self.elev.setCurrentIndex(idx)
            boundary_index = self.boundary_combo.findData(data.get('boundary_layer_id'))
            self.boundary_combo.setCurrentIndex(max(0, boundary_index))
            self.fill_nodata.setChecked(bool(data.get('fill_nodata', False)))
            self.nodata_value.setValue(float(data.get('nodata_value') or 0))
            self.update_nodata_controls()
            self._canvas_extent = data.get('captured_extent')
            self._canvas_crs = data.get('captured_crs')
            self.capture_label.setText('Captured visible map area' if self._canvas_extent else 'No extent captured')
            idx = self.extent_mode.findData(data.get('extent_mode', 'terrain'))
            self.extent_mode.setCurrentIndex(max(0, idx))
            rows = {row[0]: row for row in data.get('rows', [])}
            for j in range(self.layer_table.rowCount()):
                lid = self.layer_table.item(j, 1).data(Qt.ItemDataRole.UserRole)
                if lid not in rows:
                    continue
                rec = rows[lid]
                self._table_check(j).setChecked(bool(rec[1]))
                self.layer_table.item(j, 3).setText(str(rec[2]))
                button = self.layer_table.cellWidget(j, 4)
                button.setProperty('selectedColor', str(rec[3]))
                self._refresh_colour_button(button)
                combo = self.layer_table.cellWidget(j, 5)
                if combo.findText(str(rec[4])) >= 0:
                    combo.setCurrentText(str(rec[4]))
            self.metrics_table.setRowCount(0)
            for metric in data.get('metrics', []):
                self.add_metric(metric.get('mode', 'manual'), metric)
        except Exception as exc:
            QMessageBox.warning(self, 'Profile error', str(exc))
