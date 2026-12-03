"""Standalone offline scene export, including file://-compatible scene embedding."""
import json, pathlib, html, os, tempfile
import numpy as np
from qgis.core import QgsVectorLayer,QgsRasterLayer
from .terrain import raster_surface, contour_surface, choose_extent, boundary_extent
from .features import convert_layer
from .metrics import evaluate_metrics

ROOT=pathlib.Path(__file__).resolve().parent.parent

def export_scene(terrain_layer, layers, cfg, filename):
    destination = pathlib.Path(filename).expanduser()
    if destination.suffix.lower() not in ('.html', '.htm'):
        raise ValueError('Choose an output filename ending in .html')
    if not destination.parent.is_dir():
        raise ValueError('The output folder does not exist')
    if not terrain_layer or not terrain_layer.isValid():raise ValueError('Invalid terrain layer')
    target=terrain_layer.crs()
    # Geometry and elevations must share metric units for an honest 3D aspect.
    from qgis.core import Qgis
    if not target.isValid() or target.isGeographic() or target.mapUnits() != Qgis.DistanceUnit.Meters:
        raise ValueError('Reproject the terrain to a projected CRS in metres before exporting. Elevations must also be in metres.')
    boundary_layer_id = cfg.get('boundary_layer_id')
    bounds = boundary_extent(terrain_layer, boundary_layer_id) if boundary_layer_id else cfg.get('extent_bounds') or choose_extent(terrain_layer)
    bounds = [float(value) for value in bounds]
    if len(bounds) != 4 or not all(np.isfinite(value) for value in bounds) or bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
        raise ValueError('Invalid visualization extent')
    if isinstance(terrain_layer, QgsRasterLayer):
        terrain=raster_surface(terrain_layer,bounds,int(cfg.get('resolution',140)),
                               band=cfg.get('elevation_field',1), nodata_value=cfg.get('nodata_value'))
    else:
        terrain=contour_surface(terrain_layer,bounds,cfg.get('elevation_field','ELEV'),int(cfg.get('resolution',120)))
    geo=[]
    for layer,settings in layers:
        if layer.id()==terrain_layer.id() or not layer.isValid():continue
        if not isinstance(layer, QgsVectorLayer):continue
        geo.append(convert_layer(layer,terrain,target,settings))
    # Convert meters to local kilometres. Keep absolute elevation in metres.
    center_x=(bounds[0]+bounds[2])/2;center_y=(bounds[1]+bounds[3])/2
    manifest={
      'title':cfg.get('title','Interactive 3D GIS Visualization'),
      'subtitle':cfg.get('subtitle','Geospatial project viewer'),
      'theme':cfg.get('theme','light'),
      'terrain':{'x':[(x-center_x)/1000 for x in terrain['x']], 'y':[(y-center_y)/1000 for y in terrain['y']],
                 'z':terrain['z'], 'method':terrain['method'],
                 'nodata_count':terrain.get('nodata_count', 0), 'nodata_value':terrain.get('nodata_value')},
      'layers':geo,
      'crs':target.authid(),
      'extent':bounds,
      'vertical_exaggeration':float(cfg.get('exaggeration',1.5)),
      'source':terrain_layer.name(),
      'metrics':evaluate_metrics(cfg.get('metrics', []))
    }
    shell=(ROOT/'web'/'index.html').read_text(encoding='utf-8')
    shell=shell.replace('__TITLE__',html.escape(manifest['title'])).replace('__SUBTITLE__',html.escape(manifest['subtitle']))
    shell=shell.replace('__THEME__', 'dark' if cfg.get('theme')=='dark' else 'light')
    # JSON is embedded as inert script content for file:// compatibility. Escape
    # HTML-sensitive characters so user attribute text cannot terminate the tag.
    embedded_json=json.dumps(manifest,ensure_ascii=False,separators=(',',':'))
    for character, escaped in (('&',r'\u0026'),('<',r'\u003c'),('>',r'\u003e')):
        embedded_json=embedded_json.replace(character,escaped)
    shell=shell.replace('__SCENE_JSON__',embedded_json)
    # Inline assets last so user content cannot collide with template tokens.
    css=(ROOT/'web/css/style.css').read_text(encoding='utf-8')
    runtime=(ROOT/'web/js/plotly.min.js').read_text(encoding='utf-8')
    app=(ROOT/'web/js/app.js').read_text(encoding='utf-8')
    import re
    safe_script=lambda value: re.sub(r'</script', r'<\/script', value, flags=re.I)
    shell=shell.replace('<link rel="stylesheet" href="style.css">', '<style>'+css+'</style>')
    shell=shell.replace('<script src="js/plotly.min.js"></script>', '<script>'+safe_script(runtime)+'</script>')
    shell=shell.replace('<script src="js/app.js"></script>', '<script>'+safe_script(app)+'</script>')
    # Replace atomically; a failed export never leaves a partial HTML document.
    temp_path=None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent,
                                         suffix='.tmp', delete=False) as stream:
            temp_path=pathlib.Path(stream.name)
            stream.write(shell)
        os.replace(temp_path, destination)
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()
    return str(destination)
