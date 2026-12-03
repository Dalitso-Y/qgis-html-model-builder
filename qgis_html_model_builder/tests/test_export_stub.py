"""Smoke-test exported HTML using a minimal QGIS API test double.

This is NOT a substitute for execution inside QGIS 4.2.3.
"""
import json
import sys
import tempfile
import types
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root.parent))

class MockRectangle:
    def __init__(self,*v): self.v = tuple(v)
    def xMinimum(self): return self.v[0]
    def yMinimum(self): return self.v[1]
    def xMaximum(self): return self.v[2]
    def yMaximum(self): return self.v[3]
    def isEmpty(self): return not (self.v[2]>self.v[0] and self.v[3]>self.v[1])

class MockCrs:
    def authid(self): return 'EPSG:32735'
    def isValid(self): return True
    def isGeographic(self): return False
    def mapUnits(self): return 0

class MockRaster:
    RasterLayer=1
    def __init__(self): self.last_block=None;self.provider=self
    def isValid(self): return True
    def type(self): return 1
    def extent(self): return MockRectangle(0,0,1000,1000)
    def crs(self): return MockCrs()
    def id(self): return 'dem'
    def name(self): return 'Test DEM'
    def bandCount(self): return 2
    def dataProvider(self): return self
    def block(self,band,extent,nx,ny):
        self.last_block=(band,extent.v,nx,ny)
        return self
    def isEmpty(self): return False
    def isNoData(self,j,i): return False
    def value(self,j,i): return float(300+(i+j)*.2)

class MockFields:
    def names(self): return ['grade']

class MockFeature:
    def __init__(self,v): self.v=v
    def __getitem__(self,k): return self.v

class MockVector:
    def isValid(self): return True
    def fields(self): return MockFields()
    def featureCount(self): return 4
    def getFeatures(self):
        for v in [1,2,3,4]: yield MockFeature(v)

class MockProject:
    _instance = None
    def __init__(self): self.layers={'grades':MockVector()}
    @classmethod
    def instance(cls):
        if cls._instance is None: cls._instance=cls()
        return cls._instance
    def mapLayer(self,id): return self.layers.get(id)

class MockWkb:
    pass

core=types.ModuleType('qgis.core')
core.QgsRasterLayer=MockRaster
core.QgsVectorLayer=MockVector
core.QgsRectangle=MockRectangle
core.QgsProject=MockProject
core.QgsWkbTypes=MockWkb
core.Qgis=type('MockQgis',(),{'DistanceUnit':type('Units',(),{'Meters':0})})
core.QgsCoordinateTransform=type('QgsCoordinateTransform',(),{})
core.QgsPointXY=type('QgsPointXY',(),{})
qgis=types.ModuleType('qgis')
qgis.core=core
sys.modules['qgis']=qgis
sys.modules['qgis.core']=core

from qgis_3d_web_model_builder.core.exporter import export_scene

terrain=MockRaster()
with tempfile.TemporaryDirectory() as temp:
    out=Path(temp)
    target=export_scene(terrain,[],{
        'title':'Test GIS model','theme':'light','resolution':35,'exaggeration':1.5,
        'extent_bounds':[150,200,850,800], 'elevation_field':2,
        'metrics':[
            {'label':'Operator','mode':'manual','value':'Mirand Group'},
            {'label':'Sample sites','mode':'calculated','layer_id':'grades','aggregate':'count'},
            {'label':'Sum grade','mode':'calculated','layer_id':'grades','field':'grade','aggregate':'sum'},
            {'label':'Mean grade','mode':'calculated','layer_id':'grades','field':'grade','aggregate':'avg'},
        ]},str(out/'index.html'))
    assert terrain.last_block[0] == 2
    assert terrain.last_block[1] == (150,200,850,800)
    assert Path(target).is_file()
    import re
    document=Path(target).read_text(encoding='utf-8')
    scene=json.loads(re.search(r'<script id="scene-data" type="application/json">(.*?)</script>',document,re.S).group(1))
    assert scene['extent']==[150.,200.,850.,800.]
    assert scene['terrain']['method']=='Raster band 2 sampled from QGIS provider'
    assert scene['metrics']==[
       {'label':'Operator','value':'Mirand Group'},
       {'label':'Sample sites','value':'4'},
       {'label':'Sum grade','value':'10'},
       {'label':'Mean grade','value':'2.50'}]
    html=(out/'index.html').read_text(encoding='utf-8')
    assert 'id="scene-data"' in html and 'Mirand Group' in html
    assert [entry.name for entry in out.iterdir()]==['index.html']
    assert not re.search(r'<script[^>]+src=|<link[^>]+href=',html)
print('Mock export integration test passed (selected raster band, captured bounds, metrics, embedded HTML).')
