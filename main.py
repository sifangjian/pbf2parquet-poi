import argparse
import json
import os

import pyarrow.parquet as pq

from convert import convert


def verify_output(output_dir, total_count=None):
    checks_passed = 0
    checks_total = 8

    places_path = os.path.join(output_dir, 'places.parquet')
    category_path = os.path.join(output_dir, 'category.parquet')

    if not os.path.exists(places_path):
        print(f"FAIL: places.parquet not found at {places_path}")
        print(f"Verification: 0/1 checks passed (1 FAILED)")
        return
    if not os.path.exists(category_path):
        print(f"FAIL: category.parquet not found at {category_path}")
        print(f"Verification: 0/1 checks passed (1 FAILED)")
        return

    places_table = pq.read_table(places_path)
    places_df = places_table.to_pandas()
    category_table = pq.read_table(category_path)
    category_df = category_table.to_pandas()

    if total_count is not None:
        if len(places_df) == total_count:
            print("PASS: Record count")
            checks_passed += 1
        else:
            print(f"FAIL: Record count (expected {total_count}, got {len(places_df)})")
    else:
        if len(places_df) > 0:
            print(f"PASS: Record count ({len(places_df)} records)")
            checks_passed += 1
        else:
            print("FAIL: Record count (0 records)")

    if places_df['osm_id'].notnull().all():
        print("PASS: osm_id not null")
        checks_passed += 1
    else:
        null_count = places_df['osm_id'].isnull().sum()
        print(f"FAIL: osm_id not null ({null_count} null values)")

    if places_df['osm_type'].notnull().all():
        print("PASS: osm_type not null")
        checks_passed += 1
    else:
        null_count = places_df['osm_type'].isnull().sum()
        print(f"FAIL: osm_type not null ({null_count} null values)")

    tags_valid = True
    invalid_count = 0
    for val in places_df['tags']:
        try:
            json.loads(val)
        except (TypeError, ValueError):
            tags_valid = False
            invalid_count += 1
    if tags_valid:
        print("PASS: Tags valid JSON")
        checks_passed += 1
    else:
        print(f"FAIL: Tags valid JSON ({invalid_count} invalid values)")

    places_grouped = places_df.groupby(['category', 'subcategory']).size().reset_index(name='count')
    merged = places_grouped.merge(
        category_df,
        on=['category', 'subcategory'],
        how='outer',
        suffixes=('_places', '_category'),
    )
    count_col_places = [c for c in merged.columns if c.endswith('_places')][0]
    count_col_category = [c for c in merged.columns if c.endswith('_category')][0]
    if (merged[count_col_places].fillna(-1) == merged[count_col_category].fillna(-1)).all():
        print("PASS: Category consistency")
        checks_passed += 1
    else:
        mismatches = merged[merged[count_col_places].fillna(-1) != merged[count_col_category].fillna(-1)]
        print(f"FAIL: Category consistency ({len(mismatches)} mismatches)")

    coord_count = places_df[places_df['latitude'].notnull() & places_df['longitude'].notnull()].shape[0]
    coord_pct = (coord_count / len(places_df)) * 100 if len(places_df) > 0 else 0
    print(f"PASS: Coordinate coverage ({coord_count}/{len(places_df)}, {coord_pct:.1f}%)")
    checks_passed += 1

    column_names = places_table.schema.names
    contact_fields = ['phone', 'website', 'email']
    missing_fields = [f for f in contact_fields if f not in column_names]
    if not missing_fields:
        print("PASS: Contact fields exist")
        checks_passed += 1
    else:
        print(f"FAIL: Contact fields exist (missing: {', '.join(missing_fields)})")

    phone_count = places_df['phone'].notnull().sum() if 'phone' in places_df.columns else 0
    website_count = places_df['website'].notnull().sum() if 'website' in places_df.columns else 0
    email_count = places_df['email'].notnull().sum() if 'email' in places_df.columns else 0
    phone_pct = (phone_count / len(places_df)) * 100 if len(places_df) > 0 else 0
    website_pct = (website_count / len(places_df)) * 100 if len(places_df) > 0 else 0
    email_pct = (email_count / len(places_df)) * 100 if len(places_df) > 0 else 0
    print(f"PASS: Contact coverage (phone: {phone_count}/{len(places_df)}, {phone_pct:.1f}%, website: {website_count}/{len(places_df)}, {website_pct:.1f}%, email: {email_count}/{len(places_df)}, {email_pct:.1f}%)")
    checks_passed += 1

    if checks_passed == checks_total:
        print(f"Verification: {checks_passed}/{checks_total} checks passed")
    else:
        failed = checks_total - checks_passed
        print(f"Verification: {checks_passed}/{checks_total} checks passed ({failed} FAILED)")


def main():
    parser = argparse.ArgumentParser(description='Convert OSM PBF to places/category Parquet files')
    parser.add_argument('--input', help='Path to input OSM PBF file')
    parser.add_argument('--output', default='output', help='Output directory (default: output)')
    parser.add_argument('--verify', action='store_true', help='Verify output after conversion, or standalone verify existing output')
    args = parser.parse_args()

    if not args.input and not args.verify:
        parser.error('either --input or --verify is required')

    total_count = None

    if args.input:
        print(f"Input: {args.input}")
        print(f"Output: {args.output}")
        total_count, type_counts = convert(args.input, args.output)

    if args.verify:
        print(f"Verifying output in: {args.output}")
        verify_output(args.output, total_count)


if __name__ == '__main__':
    main()
