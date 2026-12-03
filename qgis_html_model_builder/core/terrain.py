"""CPU preprocessing, QGIS-native raster and vector elevation reads."""
import math
import numpy as np
from qgis.core import QgsRasterLayer, QgsVectorLayer, QgsWkbTypes, QgsCoordinateTransform, QgsProject, QgsPointXY


def choose_extent(layer):
    e = layer.extent()
    if e.isEmpty():
        raise ValueError('Selected terrain extent is empty')
    return [e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()]


def boundary_extent(terrain_layer, boundary_layer_id):
    """Return the boundary's rectangular extent, limited to terrain coverage.

    A boundary layer selects the export bounds; it is not a polygon mask.
    Use the project transform context for boundaries in a different CRS.
    """
    from qgis.core import Qgis
    layer = QgsProject.instance().mapLayer(boundary_layer_id)
    if layer is None or not layer.isValid():
        raise ValueError('Select an available boundary layer from the project')
    if not isinstance(layer, QgsRasterLayer) and not (
            isinstance(layer, QgsVectorLayer) and
            QgsWkbTypes.geometryType(layer.wkbType()) == Qgis.GeometryType.Polygon):
        raise ValueError('The boundary must be a polygon or raster layer')
    if not layer.crs().isValid():
        raise ValueError('The boundary layer needs a valid coordinate reference system')
    extent = layer.extent()
    if extent.isEmpty():
        raise ValueError('The boundary layer extent is empty')
    if layer.crs() != terrain_layer.crs():
        try:
            transform = QgsCoordinateTransform(layer.crs(), terrain_layer.crs(), QgsProject.instance())
            extent = transform.transformBoundingBox(extent)
        except Exception as exc:
            raise ValueError('Could not transform the boundary extent to the terrain CRS: %s' % exc) from exc
    terrain_bounds = choose_extent(terrain_layer)
    bounds = [max(extent.xMinimum(), terrain_bounds[0]),
              max(extent.yMinimum(), terrain_bounds[1]),
              min(extent.xMaximum(), terrain_bounds[2]),
              min(extent.yMaximum(), terrain_bounds[3])]
    if not all(math.isfinite(value) for value in bounds) or bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
        raise ValueError('The boundary layer does not overlap the terrain extent')
    return bounds


def raster_surface(layer, bounds, max_samples=170, band=1, nodata_value=None):
    if not isinstance(layer, QgsRasterLayer) or not layer.isValid():
        raise ValueError('Select a valid elevation raster')
    left, bottom, right, top = bounds
    band = int(band or 1)
    if band < 1 or band > layer.bandCount():
        raise ValueError('Selected DEM elevation band is not available')
    if right <= left or top <= bottom:
        raise ValueError('Terrain extent is empty or invalid')
    if nodata_value is not None:
        try:
            nodata_value = float(nodata_value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError('The NoData replacement elevation must be a finite number') from exc
        if not math.isfinite(nodata_value):
            raise ValueError('The NoData replacement elevation must be a finite number')
    nx = int(max(24, max_samples))
    ny = max(24, int(round(nx * (top-bottom)/(right-left))))
    ny = min(ny, 260)
    from qgis.core import QgsRectangle
    block = layer.dataProvider().block(band, QgsRectangle(left, bottom, right, top), nx, ny)
    if block is None or block.isEmpty():
        raise ValueError('Could not read DEM band %d' % band)
    zs = np.full((ny,nx), np.nan, dtype=float)
    for j in range(ny):
        for i in range(nx):
            if not block.isNoData(j,i):
                v = float(block.value(j,i))
                if np.isfinite(v): zs[j,i] = v
    # QGIS raster blocks run from north to south; output arrays run south to north.
    zs = zs[::-1]
    missing = ~np.isfinite(zs)
    nodata_count = int(np.count_nonzero(missing))
    if nodata_count:
        if nodata_value is None:
            raise ValueError('DEM contains NoData within the export extent. Enable a replacement elevation, choose a valid extent, or fill NoData in QGIS.')
        zs[missing] = nodata_value
    method = 'Raster band %d sampled from QGIS provider' % band
    if nodata_count:
        method += '; %s NoData grid samples replaced with %g m' % (format(nodata_count, ','), nodata_value)
    return {'x':np.linspace(left,right,nx).tolist(), 'y':np.linspace(bottom,top,ny).tolist(),
            'z':zs.tolist(), 'method':method, 'nodata_count':nodata_count,
            'nodata_value':nodata_value}


def contour_surface(layer, bounds, field, max_samples=140):
    if not isinstance(layer, QgsVectorLayer):
        raise ValueError('Contours must be a vector layer')
    if field not in layer.fields().names():
        raise ValueError('Select an existing numeric contour elevation field')
    left,bottom,right,top=bounds
    coords=[]; vals=[]
    for f in layer.getFeatures():
        try: z=float(f[field])
        except (TypeError,ValueError): continue
        if not np.isfinite(z): continue
        g=f.geometry()
        for v in g.vertices():
            coords.append((v.x(),v.y()));vals.append(z)
    if len(coords)<3:
        raise ValueError('Insufficient valid contour vertices')
    coords=np.asarray(coords,float);vals=np.asarray(vals,float)
    if len(coords)>18000:
        inds=np.linspace(0,len(coords)-1,18000,dtype=int);coords=coords[inds];vals=vals[inds]
    nx=max(30,int(max_samples));ny=min(200,max(30,int(nx*(top-bottom)/(right-left))))
    xs=np.linspace(left,right,nx);ys=np.linspace(bottom,top,ny)
    X,Y=np.meshgrid(xs,ys)
    try:
        from scipy.interpolate import LinearNDInterpolator
        interpolator=LinearNDInterpolator(coords,vals,fill_value=np.nan)
        Z=interpolator(X,Y)
        if np.isnan(Z).any():
            raise ValueError('Contour coverage does not support the complete rectangular extent; reduce extent or create a DEM in QGIS.')
        method='Delaunay linear interpolation from contour vertices'
    except ImportError:
        # Portable fallback; avoids mandatory scipy installation in QGIS.
        Z=np.empty_like(X)
        for j in range(ny):
            for i in range(nx):
                d2=np.sum((coords-[X[j,i],Y[j,i]])**2,axis=1)
                nearest=np.argpartition(d2,min(12,len(d2)-1))[:12]
                if np.min(d2[nearest])<1e-8:Z[j,i]=vals[nearest[np.argmin(d2[nearest])]]
                else:
                    w=1/np.maximum(d2[nearest],1e-6);Z[j,i]=np.dot(vals[nearest],w)/sum(w)
        method='IDW interpolation from contour vertices (approximate/extrapolated)'
    return {'x':xs.tolist(),'y':ys.tolist(),'z':Z.tolist(),'method':method}


def crs_transformer(layer, target):
    return QgsCoordinateTransform(layer.crs(), target, QgsProject.instance()) if layer.crs()!=target else None


def sample_surface(terrain, x, y):
    xs,ys=terrain['x'],terrain['y'];zs=terrain['z']
    nx=len(xs);ny=len(ys)
    i=np.clip((x-xs[0])/(xs[-1]-xs[0])*(nx-1),0,nx-1.0001)
    j=np.clip((y-ys[0])/(ys[-1]-ys[0])*(ny-1),0,ny-1.0001)
    a=int(i);b=int(j);fx=i-a;fy=j-b
    return (zs[b][a]*(1-fx)*(1-fy)+zs[b][a+1]*fx*(1-fy)+zs[b+1][a]*(1-fx)*fy+zs[b+1][a+1]*fx*fy)
