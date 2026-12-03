from pathlib import Path
import sys, tempfile, re, json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer, QgsFeature, QgsGeometry, QgsPointXY
from qgis.PyQt.QtWidgets import QWidget
from qgis.gui import QgsMapCanvas
from osgeo import gdal, osr
import numpy as np
app=QgsApplication([],False);app.initQgis()
from qgis_3d_web_model_builder.core.exporter import export_scene
from qgis_3d_web_model_builder.gui.main_dialog import ModelBuilderDialog
root=Path(__file__).resolve().parents[1]
out=root.parent/'validation';out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    dem=Path(tmp)/'dem.tif'
    ds=gdal.GetDriverByName('GTiff').Create(str(dem),40,40,1,gdal.GDT_Float32)
    ds.SetGeoTransform((500000,25,0,8501000,0,-25))
    crs=osr.SpatialReference();crs.ImportFromEPSG(32735);ds.SetProjection(crs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(np.arange(1600,dtype=float).reshape(40,40)/10+900);ds=None
    terrain=QgsRasterLayer(str(dem),'Test terrain');assert terrain.isValid()
    QgsProject.instance().addMapLayer(terrain)
    vector=QgsVectorLayer('Point?crs=EPSG:32735&field=name:string','Facilities','memory')
    feat=QgsFeature(vector.fields());feat['name']='Facility </script><script>alert(1)</script>'
    feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(500500,8500500)));vector.dataProvider().addFeatures([feat])
    QgsProject.instance().addMapLayer(vector)
    class Iface:
        def __init__(self):self.window=QWidget();self.canvas=QgsMapCanvas()
        def mainWindow(self):return self.window
        def mapCanvas(self):return self.canvas
    iface=Iface();dialog=ModelBuilderDialog(iface)
    assert dialog.terrain_combo.count()==1
    dialog.resize(780,850);dialog.show();app.processEvents()
    dialog.grab().save(str(out/'dialog.png'))
    target=out/'sample-offline.html'
    export_scene(terrain,[(vector,{'name':'Facilities','color':'#193f30','label':'name'})],
        {'title':'Landscape test','subtitle':'Synthetic terrain — export validation','resolution':40,'exaggeration':1,
         'elevation_field':1},target)
    content=target.read_text(encoding='utf-8')
    assert not re.search(r'<script[^>]+src=|<link[^>]+href=',content)
    scene=json.loads(re.search(r'<script id="scene-data" type="application/json">(.*?)</script>',content,re.S).group(1))
    assert scene['layers'][0]['count']==1
    assert '<script>alert(1)</script>' not in content
    assert len(scene['terrain']['z'])==40
    assert not list(out.glob('*.tmp'))
    # Failure leaves a previous export intact.
    prior=target.read_bytes()
    try:export_scene(None,[],{},target)
    except ValueError:pass
    else:raise AssertionError('Invalid source accepted')
    assert target.read_bytes()==prior
    dialog.close()
    del dialog
    QgsProject.instance().removeAllMapLayers()
    terrain=None
    import gc
    gc.collect()
for f in root.rglob('*.py'):
    compile(f.read_text(encoding='utf-8'),str(f),'exec')
print('PASS: QGIS 4.2.3 dialog, real DEM/vector export, inert JSON, embedded assets, atomic failure, Python syntax.')
