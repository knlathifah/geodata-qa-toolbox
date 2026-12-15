"""A small stand-in for arcpy, used only by the tests.

It mimics the parts of the ArcPy API the toolbox calls (Parameter,
Describe, da.Walk, da.SearchCursor, da.InsertCursor, management.*) so that
GeoDataQA.pyt and the arcpy backend can be exercised on any machine.
It is NOT a substitute for a final run inside ArcGIS Pro.
"""
import os
import types

# ------------------------------------------------------------- "database" --
# path -> {"shapeType", "wkid", "fields": [(name, type)], "rows": [(oid, shape, *attrs)]}
FEATURE_CLASSES = {}
WORKSPACES = {}          # workspace path -> [fc names]
PARAM_OUT = {}
CREATED = {}             # output fc path -> {"fields": [...], "rows": [...]}


def reset():
    FEATURE_CLASSES.clear(); WORKSPACES.clear(); PARAM_OUT.clear(); CREATED.clear()


class Point:
    def __init__(self, x, y):
        self.X, self.Y = x, y


class PointGeometry:
    def __init__(self, x, y):
        self.firstPoint = Point(x, y)


class MultiPartGeometry:
    """Polyline/Polygon: iterating yields parts; each part yields Points (or None between rings)."""

    def __init__(self, parts):
        self._parts = parts

    def __iter__(self):
        return iter(self._parts)


def register_fc(workspace, name, shape_type, wkid, fields, rows):
    path = os.path.join(workspace, name)
    FEATURE_CLASSES[path] = {"shapeType": shape_type, "wkid": wkid, "fields": fields, "rows": rows}
    WORKSPACES.setdefault(workspace, []).append(name)
    return path


# ------------------------------------------------------------------ API --
class ExecuteError(Exception):
    pass


class _Filter:
    def __init__(self):
        self.list = []


class Parameter:
    def __init__(self, displayName=None, name=None, datatype=None, parameterType=None,
                 direction=None, category=None, multiValue=False):
        self.displayName, self.name, self.datatype = displayName, name, datatype
        self.parameterType, self.direction = parameterType, direction
        self.filter = _Filter()
        self._value = None
        self.altered = False
        self.errorMessage = None

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, v):
        self._value = v
        self.altered = True

    @property
    def valueAsText(self):
        return None if self._value is None else str(self._value)

    def setErrorMessage(self, msg):
        self.errorMessage = msg


def SetParameterAsText(index, text):
    PARAM_OUT[index] = text


def SetParameter(index, value):
    PARAM_OUT[index] = value


class _Field:
    def __init__(self, name, type_):
        self.name, self.type = name, type_


class _SR:
    def __init__(self, wkid):
        self.factoryCode = wkid


SpatialReference = _SR


def Describe(path):
    fc = FEATURE_CLASSES[path]
    d = types.SimpleNamespace()
    d.shapeType = fc["shapeType"]
    d.spatialReference = _SR(fc["wkid"])
    d.fields = [_Field("OBJECTID", "OID"), _Field("Shape", "Geometry")] + [
        _Field(n, t) for n, t in fc["fields"]]
    return d


def Exists(path):
    return path in FEATURE_CLASSES or path in CREATED or path in _GDBS


_GDBS = set()


class _SearchCursor:
    def __init__(self, path, fields):
        fc = FEATURE_CLASSES[path]
        names = [n for n, _ in fc["fields"]]
        idx = []
        for f in fields:
            if f == "OID@":
                idx.append(0)
            elif f == "SHAPE@":
                idx.append(1)
            else:
                idx.append(2 + names.index(f))
        self._rows = [tuple(r[i] for i in idx) for r in fc["rows"]]

    def __enter__(self):
        return iter(self._rows)

    def __exit__(self, *a):
        return False


class _InsertCursor:
    def __init__(self, path, fields):
        self.path, self.fields = path, fields

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def insertRow(self, row):
        CREATED[self.path]["rows"].append(dict(zip(self.fields, row)))


def _walk(workspace, datatype=None):
    yield workspace, [], list(WORKSPACES.get(workspace, []))


da = types.SimpleNamespace(SearchCursor=_SearchCursor, InsertCursor=_InsertCursor, Walk=_walk)


def _create_gdb(folder, name):
    _GDBS.add(os.path.join(folder, name))


def _create_fc(gdb, name, geometry_type, spatial_reference=None):
    CREATED[os.path.join(gdb, name)] = {"geometry_type": geometry_type, "fields": [],
                                        "rows": [], "sr": spatial_reference}


def _add_field(fc, name, ftype, field_length=None):
    CREATED[fc]["fields"].append((name, ftype, field_length))


def _delete(path):
    CREATED.pop(path, None)


management = types.SimpleNamespace(CreateFileGDB=_create_gdb, CreateFeatureclass=_create_fc,
                                   AddField=_add_field, Delete=_delete)


class Messages:
    """Collects tool messages like the geoprocessing messages object."""

    def __init__(self):
        self.info, self.warnings, self.errors = [], [], []

    def addMessage(self, m):
        self.info.append(m)

    def addWarningMessage(self, m):
        self.warnings.append(m)

    def addErrorMessage(self, m):
        self.errors.append(m)
