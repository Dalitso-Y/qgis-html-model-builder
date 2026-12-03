"""Real QGIS regression checks for boundary extents and explicit NoData fill.

Run in the QGIS Python environment with QT_QPA_PLATFORM=offscreen.
"""
import gc
import json
import math
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle,
                       QgsVectorLayer)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis_3d_web_model_builder.core.exporter import export_scene
from qgis_3d_web_model_builder.core.terrain import boundary_extent, raster_surface


def raises_value_error(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError('Invalid input was accepted by %s' % function.__name__)


def polygon(name, rect, crs='EPSG:32735'):
    layer = QgsVectorLayer('Polygon?crs=' + crs, name, 'memory')
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromRect(rect))
    layer.dataProvider().addFeatures([feature])
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


gdal.UseExceptions()
app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
with tempfile.TemporaryDirectory() as tmp:
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32735)
    layers = []
    for name, values in [('partial', np.full((40, 40), 100.0)),
                         ('missing', np.full((40, 40), -9999.0))]:
        if name == 'partial':
            values[:10, :20] = -9999
        path = Path(tmp) / (name + '.tif')
        dataset = gdal.GetDriverByName('GTiff').Create(str(path), 40, 40, 1, gdal.GDT_Float32)
        dataset.SetGeoTransform((500000, 25, 0, 8501000, 0, -25))
        dataset.SetProjection(crs.ExportToWkt())
        band = dataset.GetRasterBand(1)
        band.SetNoDataValue(-9999)
        band.WriteArray(values)
        band = None
        dataset = None
        layers.append(QgsRasterLayer(str(path), name))
    terrain, all_missing = layers
    assert terrain.isValid() and all_missing.isValid()
    bounds = [500000, 8500000, 501000, 8501000]
    raises_value_error(raster_surface, terrain, bounds, 40)
    raises_value_error(raster_surface, all_missing, bounds, 40)
    for invalid in [float('nan'), float('inf'), -float('inf'), 'invalid']:
        raises_value_error(raster_surface, terrain, bounds, 40, nodata_value=invalid)
    filled = raster_surface(terrain, bounds, 40, nodata_value=0)
    assert filled['nodata_count'] == 200
    assert filled['nodata_value'] == 0
    assert np.count_nonzero(np.asarray(filled['z']) == 0) == 200
    assert np.count_nonzero(np.asarray(filled['z']) == 100) == 1400
    assert '200 NoData grid samples replaced with 0 m' in filled['method']
    all_filled = raster_surface(all_missing, bounds, 40, nodata_value=-5)
    assert all_filled['nodata_count'] == 1600
    assert np.all(np.asarray(all_filled['z']) == -5)
    assert math.isfinite(min(min(row) for row in all_filled['z']))

    boundary = polygon('Boundary', QgsRectangle(500100, 8500100, 500800, 8500800))
    assert boundary_extent(terrain, boundary.id()) == [500100, 8500100, 500800, 8500800]
    crossing = polygon('Crossing', QgsRectangle(499900, 8499900, 500800, 8500800))
    assert boundary_extent(terrain, crossing.id()) == [500000, 8500000, 500800, 8500800]
    outside = polygon('Outside', QgsRectangle(600000, 8500000, 601000, 8501000))
    raises_value_error(boundary_extent, terrain, outside.id())
    raises_value_error(boundary_extent, terrain, 'missing-layer')
    empty = QgsVectorLayer('Polygon?crs=EPSG:32735', 'Empty', 'memory')
    project.addMapLayer(empty)
    raises_value_error(boundary_extent, terrain, empty.id())
    point = QgsVectorLayer('Point?crs=EPSG:32735', 'Point', 'memory')
    project.addMapLayer(point)
    raises_value_error(boundary_extent, terrain, point.id())

    geographic = QgsCoordinateReferenceSystem('EPSG:4326')
    to_geographic = QgsCoordinateTransform(terrain.crs(), geographic, project)
    geographic_rect = to_geographic.transformBoundingBox(boundary.extent())
    reprojected = polygon('Geographic boundary', geographic_rect, 'EPSG:4326')
    transformed = QgsCoordinateTransform(geographic, terrain.crs(), project).transformBoundingBox(reprojected.extent())
    expected = [max(transformed.xMinimum(), bounds[0]), max(transformed.yMinimum(), bounds[1]),
                min(transformed.xMaximum(), bounds[2]), min(transformed.yMaximum(), bounds[3])]
    assert np.allclose(boundary_extent(terrain, reprojected.id()), expected)
    project.addMapLayer(all_missing)
    assert boundary_extent(terrain, all_missing.id()) == bounds

    # Full exporter must use the boundary, pass an explicit zero, and serialize provenance.
    target = Path(tmp) / 'model.html'
    export_scene(terrain, [], {'boundary_layer_id': boundary.id(), 'resolution': 40,
                               'nodata_value': 0, 'elevation_field': 1}, target)
    content = target.read_text(encoding='utf-8')
    scene = json.loads(re.search(r'<script id="scene-data" type="application/json">(.*?)</script>', content, re.S).group(1))
    assert scene['extent'] == [500100, 8500100, 500800, 8500800]
    assert scene['terrain']['nodata_value'] == 0
    assert scene['terrain']['nodata_count'] > 0
    assert all(math.isfinite(value) for row in scene['terrain']['z'] for value in row)
    assert not re.search(r'<script[^>]+src=|<link[^>]+href=', content)
    # Failed boundary selection cannot replace a previous valid file.
    prior = target.read_bytes()
    raises_value_error(export_scene, terrain, [], {'boundary_layer_id': outside.id()}, target)
    assert target.read_bytes() == prior

    project.removeAllMapLayers()
    terrain = all_missing = None
    layers.clear()
    gc.collect()

print('PASS: real QGIS boundary extents, CRS transforms, overlap errors, zero/default NoData fill, all-NoData fill, finite validation, embedded provenance and atomic failure.')
