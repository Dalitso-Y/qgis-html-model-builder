"""Evaluate user-selected project metrics against QGIS layer attributes.

No source layer is changed. Invalid calculations generate clear exceptions,
not a fabricated zero or blank result.
"""
import math
from qgis.core import QgsProject, QgsVectorLayer


def _format_numeric(value):
    if value is None or not math.isfinite(value):
        return 'N/A'
    if abs(value - round(value)) < 1e-8:
        return '{:,}'.format(round(value))
    return '{:,.2f}'.format(value)


def evaluate_metrics(items):
    """Return display-ready {label,value} metrics from validated profile rows."""
    result = []
    for item in items or []:
        label = str(item.get('label', '')).strip()
        if not label:
            continue
        if item.get('mode') == 'manual':
            result.append({'label': label, 'value': str(item.get('value', '')).strip()})
            continue
        layer_id = item.get('layer_id')
        layer = QgsProject.instance().mapLayer(layer_id) if layer_id else None
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            raise ValueError('Metric "%s": its vector source layer is unavailable' % label)
        aggregate = item.get('aggregate', 'count')
        if aggregate == 'count':
            result.append({'label': label, 'value': _format_numeric(float(layer.featureCount()))})
            continue
        field = item.get('field', '')
        if not field or field not in layer.fields().names():
            raise ValueError('Metric "%s": choose an existing numeric attribute field' % label)
        nums = []
        for feature in layer.getFeatures():
            try:
                v = float(feature[field])
            except (ValueError, TypeError, OverflowError):
                continue
            if math.isfinite(v):
                nums.append(v)
        if not nums:
            raise ValueError('Metric "%s": no valid numeric values in %s' % (label, field))
        methods = {
            'sum': lambda: sum(nums),
            'avg': lambda: sum(nums) / len(nums),
            'min': lambda: min(nums),
            'max': lambda: max(nums),
        }
        if aggregate not in methods:
            raise ValueError('Metric "%s": unknown calculation %s' % (label, aggregate))
        result.append({'label': label, 'value': _format_numeric(methods[aggregate]())})
    return result
