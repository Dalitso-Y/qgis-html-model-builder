"""Static contract checks. No running QGIS required."""
from pathlib import Path
from configparser import ConfigParser
root=Path(__file__).resolve().parents[1]
p=ConfigParser();p.read(root/'metadata.txt',encoding='utf-8')
g=p['general']
assert g['name']=='HTML model builder'
assert g['author']=='Dalitso Yambani'
assert g['version']=='0.3.1'
assert g['qgisminimumversion'].startswith('4.')
assert float(g['qgismaximumversion']) >= 4.2
assert all(s in g['tags'] for s in ['webmap','terrain modelling','html','dem','topography'])
assert 'supportsQt6' not in (root/'metadata.txt').read_text()
assert (root/'icon.png').stat().st_size > 100
for f in ['__init__.py','plugin.py','gui/main_dialog.py','core/exporter.py','core/terrain.py','core/features.py',
          'core/metrics.py','web/index.html','web/js/plotly.min.js','web/js/app.js']:
    assert (root/f).is_file(),f
for f in root.rglob('*.py'):
    compile(f.read_text(encoding='utf-8'),str(f),'exec')
assert 'id="scene-data"' in (root/'web/index.html').read_text()
assert '__SCENE_JSON__' in (root/'web/index.html').read_text()
assert 'JSON.parse(embedded.textContent)' in (root/'web/js/app.js').read_text()
assert "shell.replace('__SCENE_JSON__'" in (root/'core/exporter.py').read_text()
app=(root/'web/js/app.js').read_text(encoding='utf-8')
assert 'styledPaths' in app and "m.metrics?.length" in app
style=(root/'web/css/style.css').read_text(encoding='utf-8')
assert 'Calibri' in style
ui=(root/'gui/main_dialog.py').read_text(encoding='utf-8')
for s in ['Overlay layers', 'Terrain and area', 'Viewer heading', '4. Export', 'Processing log',
          'Capture current map window', 'dotted', 'diamond', 'Add manual metric', 'Add calculated metric']:
    assert s in ui, s
print('Static plugin contract passed.')

# Interface literals must not reintroduce the mojibake reported in v0.3.0.
assert ui.isascii()
template = (root/'web/index.html').read_text(encoding='utf-8')
assert 'id="north-arrow"' in template and '<svg' in template
for removed in ('home', 'top', 'east'):
    assert ('id="' + removed + '"') not in template
