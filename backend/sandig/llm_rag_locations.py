from dataclasses import dataclass
from datetime import date
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field

from sandig.rag_catalog import HttpsUrl

BAGUIO_CENTER = (16.4023, 120.5960)
GEOJSON_PATH = Path(__file__).resolve().parents[1] / 'data' / 'geo_baguio_barangays.geojson'
EVACUATION_AREAS_PATH = Path(__file__).resolve().parents[1] / 'data' / 'baguio_evacuation_areas.json'


@dataclass(frozen=True)
class BarangayLocationMatch:
    inside_baguio: bool
    psgc: str | None
    name: str | None
    matched_by: str
    distance_meters: float
    nearby_barangays: tuple[str, ...]
    accuracy_meters: float | None = None


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_polygon(lon: float, lat: float, polygon: list[list[list[float]]]) -> bool:
    if not polygon or not _point_in_ring(lon, lat, polygon[0]):
        return False
    return not any(_point_in_ring(lon, lat, hole) for hole in polygon[1:])


def _ring_centroid_and_bbox(polygons: list[list[list[list[float]]]]) -> tuple[float, float, tuple[float, float, float, float]]:
    lons = [pt[0] for poly in polygons for pt in (poly[0] if poly else [])]
    lats = [pt[1] for poly in polygons for pt in (poly[0] if poly else [])]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)
    return sum(lats) / len(lats), sum(lons) / len(lons), (min_lon, min_lat, max_lon, max_lat)


@lru_cache(maxsize=1)
def load_baguio_geometries() -> tuple[dict, ...]:
    if not GEOJSON_PATH.is_file():
        return ()
    data = json.loads(GEOJSON_PATH.read_text(encoding='utf-8'))
    compiled = []
    for feature in data.get('features', []):
        props = feature.get('properties') or {}
        geom = feature.get('geometry') or {}
        gtype = geom.get('type')
        coords = geom.get('coordinates') or []
        if gtype == 'Polygon':
            polygons = [coords]
        elif gtype == 'MultiPolygon':
            polygons = coords
        else:
            continue
        clat, clon, bbox = _ring_centroid_and_bbox(polygons)
        compiled.append({
            'psgc': str(props.get('psgc', '')),
            'name': str(props.get('name', '')),
            'polygons': polygons,
            'centroid': (clat, clon),
            'bbox': bbox,
        })
    return tuple(compiled)


def locate_baguio_barangay(
    latitude: float,
    longitude: float,
    accuracy: float | None = None,
) -> BarangayLocationMatch:
    geometries = load_baguio_geometries()
    if not geometries:
        dist = _haversine_meters(latitude, longitude, *BAGUIO_CENTER)
        return BarangayLocationMatch(False, None, None, 'no_geometry', dist, (), accuracy)

    matched = None
    for item in geometries:
        min_lon, min_lat, max_lon, max_lat = item['bbox']
        if not (min_lon <= longitude <= max_lon and min_lat <= latitude <= max_lat):
            continue
        if any(_point_in_polygon(longitude, latitude, poly) for poly in item['polygons']):
            matched = item
            break

    ranked = sorted(
        ((_haversine_meters(latitude, longitude, *item['centroid']), item) for item in geometries),
        key=lambda pair: pair[0],
    )

    if matched is not None:
        radius = max(float(accuracy or 0.0), 300.0)
        nearby = tuple(
            item['name']
            for dist, item in ranked
            if item['psgc'] != matched['psgc'] and dist <= radius
        )[:4]
        return BarangayLocationMatch(
            inside_baguio=True,
            psgc=matched['psgc'],
            name=matched['name'],
            matched_by='polygon',
            distance_meters=0.0,
            nearby_barangays=nearby,
            accuracy_meters=accuracy,
        )

    nearest_dist, nearest = ranked[0]
    if nearest_dist <= 1500.0:
        nearby = tuple(item['name'] for _, item in ranked[1:4])
        return BarangayLocationMatch(
            inside_baguio=True,
            psgc=nearest['psgc'],
            name=nearest['name'],
            matched_by='nearest_boundary',
            distance_meters=round(nearest_dist, 1),
            nearby_barangays=nearby,
            accuracy_meters=accuracy,
        )

    city_dist = _haversine_meters(latitude, longitude, *BAGUIO_CENTER)
    return BarangayLocationMatch(
        inside_baguio=False,
        psgc=None,
        name=None,
        matched_by='outside_baguio',
        distance_meters=round(city_dist, 1),
        nearby_barangays=(),
        accuracy_meters=accuracy,
    )


@lru_cache(maxsize=1)
def load_evacuation_areas() -> tuple[dict, ...]:
    if not EVACUATION_AREAS_PATH.is_file():
        return ()
    data = json.loads(EVACUATION_AREAS_PATH.read_text(encoding='utf-8'))
    return tuple(data.get('centers', []))


def find_barangay_geometry(psgc: str | None = None, name: str | None = None) -> dict | None:
    geometries = load_baguio_geometries()
    if psgc:
        for item in geometries:
            if item['psgc'] == psgc:
                return item
    if name:
        target = ' '.join(name.casefold().split())
        for item in geometries:
            if ' '.join(item['name'].casefold().split()) == target:
                return item
    return None


def nearest_evacuation_areas(
    latitude: float,
    longitude: float,
    *,
    limit: int = 6,
    preferred_psgc: str | None = None,
) -> tuple[list[dict], dict | None]:
    """Return (top_nearest_centers, nearest_major_center) from official Baguio LDRRM Table 1.14 sites."""
    centers = load_evacuation_areas()
    if not centers:
        return [], None
    scored = []
    majors = []
    for center in centers:
        same_barangay = bool(preferred_psgc and center.get('psgc') == preferred_psgc)
        dist = 0.0 if same_barangay else _haversine_meters(
            latitude, longitude, float(center['latitude']), float(center['longitude'])
        )
        entry = {
            **center,
            'distance_meters': round(dist, 1),
            'same_barangay': same_barangay,
        }
        scored.append(entry)
        if center.get('tier') == 'major':
            majors.append(entry)
    scored.sort(key=lambda c: (not c['same_barangay'], c['distance_meters'], 0 if c['tier'] == 'major' else 1, c['name']))
    majors.sort(key=lambda c: (c['distance_meters'], c['name']))
    return scored[:limit], (majors[0] if majors else None)


class Barangay(BaseModel):
    id: Annotated[str, Field(pattern=r'^1430300[0-9]{3}$')]
    name: Annotated[str, Field(min_length=1)]


class BarangaySource(BaseModel):
    publisher: str
    url: HttpsUrl
    as_of: date


class BarangayCatalog(BaseModel):
    barangays: list[Barangay]
    source: BarangaySource


def load_barangays() -> BarangayCatalog:
    roster_path = Path(__file__).resolve().parents[1] / 'data' / 'roster_baguio_barangays.tsv'
    records = roster_path.read_text(encoding='utf-8').splitlines()
    entries = []
    for record in records:
        code, name = record.split('\t')
        entries.append(Barangay(id=code, name=name))
    if len(entries) != 129 or len({entry.id for entry in entries}) != len(entries):
        raise ValueError('Invalid Baguio barangay roster')
    return BarangayCatalog(
        barangays=sorted(entries, key=lambda entry: entry.name.casefold()),
        source=BarangaySource(publisher='Philippine Statistics Authority', as_of=date(2025, 7, 31),
                              url='https://psa.gov.ph/classification/psgc/barangays/1430300000'),
    )
