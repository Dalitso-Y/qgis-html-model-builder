"""Native Qt regressions for the maintenance report: naming, reset, controls and profiles."""
from pathlib import Path
import json
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer, QgsFeature, QgsGeometry
from qgis.PyQt.QtCore import Qt, QCoreApplication, QEvent
from qgis.PyQt.QtGui import QFontDatabase
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QWidget, QDialog, QFileDialog, QPushButton, QGroupBox
from qgis.gui import QgsMapCanvas
from osgeo import gdal, osr
import numpy as np

app = QgsApplication([], False)
app.initQgis()
gdal.UseExceptions()
# The offscreen platform does not discover Windows fonts automatically.
for font in ('segoeui.ttf', 'arial.ttf'):
    font_file = Path('C:/Windows/Fonts') / font
    if font_file.is_file():
        QFontDatabase.addApplicationFont(str(font_file))

from qgis_3d_web_model_builder.gui.main_dialog import ModelBuilderDialog
from qgis_3d_web_model_builder.plugin import ModelBuilderPlugin

class Iface:
    def __init__(self):
        self.window = QWidget()
        self.canvas = QgsMapCanvas()
    def mainWindow(self):
        return self.window
    def mapCanvas(self):
        return self.canvas

project = QgsProject.instance()
iface = Iface()
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    raster_file = str(temp / 'dem.tif')
    ds = gdal.GetDriverByName('GTiff').Create(raster_file, 30, 30, 2, gdal.GDT_Float32)
    ds.SetGeoTransform((500000, 10, 0, 8500300, 0, -10))
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32735)
    ds.SetProjection(crs.ExportToWkt())
    for band in (1, 2):
        ds.GetRasterBand(band).WriteArray(np.arange(900).reshape(30, 30) / 100 + band * 50.0)
    ds = None
    terrain = QgsRasterLayer(raster_file, 'DEM')
    boundary = QgsVectorLayer('Polygon?crs=EPSG:32735', 'Boundary', 'memory')
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt('POLYGON((500020 8500020,500100 8500020,500100 8500100,500020 8500100,500020 8500020))'))
    boundary.dataProvider().addFeatures([feature])
    contours = QgsVectorLayer('LineString?crs=EPSG:32735&field=ELEV:double', 'Z Contours', 'memory')
    for layer in (terrain, boundary, contours):
        assert layer.isValid()
        project.addMapLayer(layer)
    project.setFileName(str(temp / 'Bumuntu Estate.qgz'))
    project.setTitle('A different project title')

    plugin = ModelBuilderPlugin(iface)
    plugin.run()
    dialog = plugin.dialog
    app.processEvents()
    assert Path(dialog.folder.text()) == temp / 'Bumuntu Estate.html'
    assert '4. Export' in [box.title() for box in dialog.findChildren(QGroupBox)]
    assert all('Save one' not in box.title() for box in dialog.findChildren(QGroupBox))
    assert dialog.elev.count() == 2
    assert dialog.elev.itemText(0).startswith('1: ')
    assert dialog.nodata_value.isEnabled() is False
    dialog.fill_nodata.setChecked(True)
    dialog.nodata_value.setValue(-12.5)
    assert dialog.settings()[1]['nodata_value'] == -12.5
    dialog.terrain_combo.setCurrentIndex(dialog.terrain_combo.findData(contours.id()))
    assert not dialog.fill_nodata.isEnabled()
    assert dialog.settings()[1]['nodata_value'] is None
    dialog.terrain_combo.setCurrentIndex(dialog.terrain_combo.findData(terrain.id()))
    dialog.nodata_value.setValue(0)
    assert dialog.settings()[1]['nodata_value'] == 0.0

    assert not dialog.boundary_combo.isEnabled()
    dialog.extent_mode.setCurrentIndex(dialog.extent_mode.findData('boundary'))
    assert dialog.boundary_combo.isEnabled()
    dialog.boundary_combo.setCurrentIndex(dialog.boundary_combo.findData(boundary.id()))
    assert dialog.settings()[1]['boundary_layer_id'] == boundary.id()

    swatches = [dialog.layer_table.cellWidget(row, 4) for row in range(dialog.layer_table.rowCount())]
    assert all(button.text() == '' and button.accessibleName() == 'Select symbol colour' for button in swatches)
    assert any(button.text() == 'Browse...' for button in dialog.findChildren(QPushButton))
    assert all('â' not in button.text() and 'Ã' not in button.text() for button in dialog.findChildren(QPushButton))

    # Save/load new settings without losing an explicit zero replacement.
    profile = temp / 'profile.json'
    original_save, original_open = QFileDialog.getSaveFileName, QFileDialog.getOpenFileName
    QFileDialog.getSaveFileName = lambda *args: (str(profile), '')
    dialog.save_profile()
    dialog.reset_defaults()
    QFileDialog.getOpenFileName = lambda *args: (str(profile), '')
    dialog.load_profile()
    QFileDialog.getSaveFileName, QFileDialog.getOpenFileName = original_save, original_open
    assert dialog.extent_mode.currentData() == 'boundary'
    assert dialog.boundary_combo.currentData() == boundary.id()
    assert dialog.fill_nodata.isChecked()
    assert dialog.settings()[1]['nodata_value'] == 0.0

    def dirty():
        dialog.log.setPlainText('Old log')
        dialog.progress.setValue(100)
        dialog.res.setValue(200)
        dialog.exag.setValue(2)
        dialog.title.setText('Custom title')
        dialog.folder.setText(str(temp / 'custom.html'))
        dialog.add_metric('manual', {'value': 'Test'})
        dialog.layer_table.item(0, 3).setText('Custom label')
        dialog._canvas_extent = [1, 2, 3, 4]
        dialog._canvas_crs = 'EPSG:32735'

    def check_reset():
        assert dialog.log.toPlainText() == ''
        assert dialog.progress.value() == 0
        assert dialog.metrics_table.rowCount() == 0
        assert dialog.extent_mode.currentData() == 'terrain'
        assert dialog.boundary_combo.currentData() is None
        assert dialog.res.value() == 120
        assert dialog.exag.value() == 1
        assert not dialog.fill_nodata.isChecked()
        assert not dialog.nodata_value.isEnabled()
        assert dialog._canvas_extent is None
        assert dialog.title.text() == 'Interactive 3D GIS Visualization'
        assert Path(dialog.folder.text()).name == 'Bumuntu Estate.html'
        for row in range(dialog.layer_table.rowCount()):
            assert dialog.layer_table.item(row, 3).text() == dialog.layer_table.item(row, 1).text()

    # Close button, window close and Escape must all clear cached-dialog state.
    for closer in ('button', 'window', 'escape'):
        dirty()
        dialog.show()
        app.processEvents()
        if closer == 'button':
            next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Close').click()
        elif closer == 'window':
            dialog.close()
        else:
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
        app.processEvents()
        assert not dialog.isVisible(), closer
        check_reset()
        plugin.run()
        app.processEvents()
        check_reset()

    # Closing while export is active must leave state alone.
    dirty()
    dialog._exporting = True
    dialog.close()
    dialog.reject()
    assert dialog.isVisible()
    assert dialog.log.toPlainText() == 'Old log'
    dialog._exporting = False
    dialog.close()
    check_reset()

    # Saved project naming, unsaved names, Unicode and platform-invalid characters.
    for suffix in ('.qgs', '.qgz'):
        project.setFileName(str(temp / ('My project' + suffix)))
        assert dialog.default_output_path() == temp / 'My project.html'
    project.setFileName('')
    project.setTitle('Site: East/West?')
    assert dialog.default_output_path().name == 'Site_ East_West_.html'
    project.setTitle('CON')
    assert dialog.default_output_path().name == '_CON.html'
    project.setTitle('Terrain été')
    assert dialog.default_output_path().name == 'Terrain été.html'
    project.setTitle('')
    assert dialog.default_output_path().name == 'Untitled_Project.html'

    # Reopening after a project switch uses the new project's filename.
    project.setFileName(str(temp / 'Second project.qgz'))
    plugin.run()
    assert Path(dialog.folder.text()) == temp / 'Second project.html'
    # Raising an open dialog must preserve deliberate edits.
    dialog.folder.setText(str(temp / 'custom-open.html'))
    plugin.run()
    assert Path(dialog.folder.text()).name == 'custom-open.html'
    dialog.close()

    # Final useful screenshot with native font loaded for the offscreen test.
    project.setFileName(str(temp / 'Bumuntu Estate.qgz'))
    dialog.reset_defaults()
    dialog.show()
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    output = Path(__file__).resolve().parents[2] / 'validation'
    output.mkdir(exist_ok=True)
    dialog.grab().save(str(output / 'dialog-v0.3.1.png'))
    dialog.close()
    plugin.dialog = None
    del dialog
    project.removeAllMapLayers()
    terrain = None
    layer = None
    import gc
    gc.collect()

print('PASS: project filenames, boundary/NoData controls, colour swatches, profiles, Close/X/Esc reset, export close guard.')
