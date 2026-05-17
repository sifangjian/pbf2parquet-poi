import json
import os
from collections import defaultdict

import osmium
import pyarrow as pa
import pyarrow.parquet as pq

CATEGORY_PRIORITY = [
    'amenity', 'shop', 'tourism', 'leisure', 'office', 'craft',
    'historic', 'healthcare', 'emergency', 'natural', 'place',
    'building', 'landuse', 'highway', 'aeroway', 'railway',
    'waterway', 'man_made', 'power', 'military', 'boundary',
]

METADATA_KEYS = frozenset({
    'name', 'source', 'wikipedia', 'wikidata', 'created_by',
    'note', 'fixme', 'todo', 'description', 'image', 'url',
    'website', 'phone', 'opening_hours',
})

METADATA_PREFIXES = ('name:', 'addr:', 'contact:')

PLACES_SCHEMA = pa.schema([
    pa.field('osm_id', pa.int64()),
    pa.field('osm_type', pa.string()),
    pa.field('name', pa.string()),
    pa.field('name_en', pa.string()),
    pa.field('latitude', pa.float64()),
    pa.field('longitude', pa.float64()),
    pa.field('category', pa.string()),
    pa.field('subcategory', pa.string()),
    pa.field('addr_street', pa.string()),
    pa.field('addr_housenumber', pa.string()),
    pa.field('addr_city', pa.string()),
    pa.field('addr_postcode', pa.string()),
    pa.field('addr_country', pa.string()),
    pa.field('addr_state', pa.string()),
    pa.field('phone', pa.string()),
    pa.field('website', pa.string()),
    pa.field('email', pa.string()),
    pa.field('tags', pa.string()),
])

CATEGORY_SCHEMA = pa.schema([
    pa.field('category', pa.string()),
    pa.field('subcategory', pa.string()),
    pa.field('count', pa.int64()),
])

BATCH_SIZE = 100000


def _is_metadata_key(key):
    if key in METADATA_KEYS:
        return True
    return any(key.startswith(p) for p in METADATA_PREFIXES)


def get_primary_category(tags):
    for key in CATEGORY_PRIORITY:
        if key in tags:
            return (key, tags[key])
    for key in tags:
        if not _is_metadata_key(key):
            return (key, tags[key])
    return (None, None)


class PlacesHandler(osmium.SimpleHandler):
    def __init__(self, writer):
        super().__init__()
        self.records = []
        self.category_counts = defaultdict(int)
        self.writer = writer
        self.total_count = 0
        self.type_counts = {'node': 0, 'way': 0, 'relation': 0}
        self._phase_started = set()

    def _flush(self):
        if len(self.records) >= BATCH_SIZE:
            table = pa.Table.from_pylist(self.records, schema=PLACES_SCHEMA)
            self.writer.write_table(table)
            self.total_count += len(self.records)
            self.records = []
            print(f"[Progress] Flushed batch: {self.total_count} records written (nodes: {self.type_counts['node']}, ways: {self.type_counts['way']}, relations: {self.type_counts['relation']})")

    def _make_record(self, osm_id, osm_type, tags, lat, lon):
        tags_dict = dict(tags)
        category, subcategory = get_primary_category(tags_dict)
        self.category_counts[(category, subcategory)] += 1
        return {
            'osm_id': osm_id,
            'osm_type': osm_type,
            'name': tags_dict.get('name'),
            'name_en': tags_dict.get('name:en'),
            'latitude': lat,
            'longitude': lon,
            'category': category,
            'subcategory': subcategory,
            'addr_street': tags_dict.get('addr:street'),
            'addr_housenumber': tags_dict.get('addr:housenumber'),
            'addr_city': tags_dict.get('addr:city'),
            'addr_postcode': tags_dict.get('addr:postcode'),
            'addr_country': tags_dict.get('addr:country'),
            'addr_state': tags_dict.get('addr:state'),
            'phone': tags_dict.get('phone') or tags_dict.get('contact:phone'),
            'website': tags_dict.get('website') or tags_dict.get('contact:website'),
            'email': tags_dict.get('email') or tags_dict.get('contact:email'),
            'tags': json.dumps(tags_dict, ensure_ascii=False),
        }

    def node(self, n):
        if not n.tags:
            return
        self.type_counts['node'] += 1
        try:
            lat = n.location.lat
            lon = n.location.lon
        except osmium.InvalidLocationError:
            lat = None
            lon = None
        self.records.append(self._make_record(n.id, 'node', n.tags, lat, lon))
        self._flush()

    def way(self, w):
        if not w.tags:
            return
        if 'way' not in self._phase_started:
            self._phase_started.add('way')
            print(">>> Processing ways...")
        self.type_counts['way'] += 1
        lats = []
        lons = []
        try:
            for node in w.nodes:
                if node.location.valid():
                    lats.append(node.location.lat)
                    lons.append(node.location.lon)
        except osmium.InvalidLocationError:
            pass
        if lats:
            lat = sum(lats) / len(lats)
            lon = sum(lons) / len(lons)
        else:
            lat = None
            lon = None
        self.records.append(self._make_record(w.id, 'way', w.tags, lat, lon))
        self._flush()

    def relation(self, r):
        if not r.tags:
            return
        if 'relation' not in self._phase_started:
            self._phase_started.add('relation')
            print(">>> Processing relations...")
        self.type_counts['relation'] += 1
        self.records.append(self._make_record(r.id, 'relation', r.tags, None, None))
        self._flush()


def convert(input_path: str, output_dir: str) -> tuple:
    file_size_mb = os.path.getsize(input_path) / (1024 * 1024)
    print(f"Input file: {input_path} ({file_size_mb:.1f} MB)")

    os.makedirs(output_dir, exist_ok=True)

    places_path = os.path.join(output_dir, 'places.parquet')
    writer = pq.ParquetWriter(places_path, PLACES_SCHEMA, compression='snappy')

    handler = PlacesHandler(writer)
    reader = osmium.io.Reader(input_path)
    lh = osmium.NodeLocationsForWays(osmium.index.create_map('sparse_mem_array'))
    lh.ignore_errors()
    osmium.apply(reader, lh, handler)
    reader.close()

    if handler.records:
        table = pa.Table.from_pylist(handler.records, schema=PLACES_SCHEMA)
        writer.write_table(table)
        handler.total_count += len(handler.records)
        handler.records = []

    writer.close()

    category_path = os.path.join(output_dir, 'category.parquet')
    filtered_counts = {k: v for k, v in handler.category_counts.items() if k[0] is not None}
    cat_data = [
        {'category': cat, 'subcategory': sub, 'count': count}
        for (cat, sub), count in sorted(filtered_counts.items())
    ]
    cat_table = pa.Table.from_pylist(cat_data, schema=CATEGORY_SCHEMA)
    pq.write_table(cat_table, category_path)

    print(f"Total records: {handler.total_count}")
    print(f"  Nodes: {handler.type_counts['node']}, Ways: {handler.type_counts['way']}, Relations: {handler.type_counts['relation']}")
    print(f"Categories: {len(filtered_counts)}")
    print(f"Output files:")
    places_size_mb = os.path.getsize(places_path) / (1024 * 1024)
    category_size_mb = os.path.getsize(category_path) / (1024 * 1024)
    print(f"  {places_path} ({places_size_mb:.1f} MB)")
    print(f"  {category_path} ({category_size_mb:.1f} MB)")

    return handler.total_count, handler.type_counts
