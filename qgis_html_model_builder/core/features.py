"""Convert QGIS geometry and selected attributes to a portable scene manifest."""
import math
from qgis.core import QgsWkbTypes, QgsPointXY, Qgis
from .terrain import sample_surface,crs_transformer

def _coord(x,y,t):
    p=t.transform(QgsPointXY(x,y)) if t is not None else QgsPointXY(x,y)
    return float(p.x()),float(p.y())

def _line_paths(geom):
    if geom.isMultipart(): return [[(p.x(),p.y()) for p in line] for line in geom.asMultiPolyline()]
    return [[(p.x(),p.y()) for p in geom.asPolyline()]]

def _rings(geom):
    polys=geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()]
    return [[[(p.x(),p.y()) for p in ring] for ring in poly] for poly in polys]

def convert_layer(layer, terrain, target_crs, settings, max_features=15000):
    typ=QgsWkbTypes.geometryType(layer.wkbType()); tr=crs_transformer(layer,target_crs)
    left,low,right,high=terrain['x'][0],terrain['y'][0],terrain['x'][-1],terrain['y'][-1]
    origin=((left+right)/2,(low+high)/2)
    features=[]; fieldnames=layer.fields().names()
    for idx,f in enumerate(layer.getFeatures()):
        if idx>=max_features:
            raise ValueError('Layer %s exceeds the 15,000 feature export limit. Filter or clip it before exporting.' % layer.name())
        geom=f.geometry()
        if geom.isNull() or geom.isEmpty():continue
        selected=settings.get('fields',fieldnames[:10])
        props={k:(str(f[k]) if f[k] is not None else '') for k in selected if k in fieldnames}
        label_field=settings.get('label','')
        name=str(f[label_field]) if label_field in fieldnames else f'{layer.name()} #{f.id()}'
        offset=float(settings.get('offset',3))
        def xyz(x,y):
            x,y=_coord(x,y,tr)
            if not (left<=x<=right and low<=y<=high): return None
            return [round((x-origin[0])/1000,5),round((y-origin[1])/1000,5),round(sample_surface(terrain,x,y)+offset,2)]
        geometries=[]
        if typ==Qgis.GeometryType.Point:
            ps=geom.asMultiPoint() if geom.isMultipart() else [geom.asPoint()]
            geometries=[xyz(p.x(),p.y()) for p in ps]
            geometries=[p for p in geometries if p]
        elif typ==Qgis.GeometryType.Line:
            for path in _line_paths(geom):
                arr=[]
                for a,b in zip(path,path[1:]):
                    x0,y0=_coord(*a,tr);x1,y1=_coord(*b,tr)
                    steps=max(1,min(250,int(math.hypot(x1-x0,y1-y0)/100)+1))
                    for i in range(steps):
                        r=i/steps;p=xyz(a[0]+(b[0]-a[0])*r,a[1]+(b[1]-a[1])*r)
                        if p:arr.append(p)
                if path:
                    p=xyz(*path[-1]);
                    if p:arr.append(p)
                if len(arr)>1:geometries.append(arr)
        elif typ==Qgis.GeometryType.Polygon:
            for poly in _rings(geom):
                for ring in poly:
                    arr=[]
                    for a,b in zip(ring,ring[1:]):
                        x0,y0=_coord(*a,tr);x1,y1=_coord(*b,tr)
                        steps=max(1,min(250,int(math.hypot(x1-x0,y1-y0)/100)+1))
                        for i in range(steps):
                            r=i/steps;p=xyz(a[0]+(b[0]-a[0])*r,a[1]+(b[1]-a[1])*r)
                            if p:arr.append(p)
                    if ring:
                        p=xyz(*ring[-1]);
                        if p:arr.append(p)
                    if len(arr)>2:geometries.append(arr)
        if geometries:features.append({'name':name,'properties':props,'geometry':geometries})
    return {'id':layer.id(),'name':settings.get('name',layer.name()),'geometry':['point','line','polygon'][int(typ)], 'style':settings,'features':features,'count':len(features)}
