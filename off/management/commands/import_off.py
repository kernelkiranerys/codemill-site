"""
Django management command: import_off

Downloads the Open Food Facts CSV dump and loads it into the off.sqlite3 DB.

Usage
-----
    python manage.py import_off                 # download + import fresh
    python manage.py import_off --csv path.csv  # use an existing local dump
    python manage.py import_off --skip-download --csv existing.csv

The OFF CSV is ~0.9 GB compressed / ~9 GB uncompressed / ~3M+ rows. The
importer streams line-by-line so memory stays flat at a few MB regardless.

Pipeline
--------
1. Download (or reuse local CSV) the dump from official OFF mirror.
2. Open the off DB; drop the AI/AD/AU FTS triggers (so bulk inserts don't
   fire FTS writes 3M times).
3. BEGIN TRANSACTION; DELETE FROM off_product; batched executemany inserts
   (5_000 rows per batch) — one big transaction keeps it fast.
4. Rebuild FTS index via `INSERT INTO off_product_fts(rowid, name)
   SELECT id, name FROM off_product;`.
5. Recreate the triggers; commit.
6. VACUUM to compact the DB file (optional, off by default).

Skipping rules (rows with no usable data are dropped):
- empty product_name AND empty generic_name
- empty barcode
- empty calories AND empty protein AND empty carbs AND empty fat
"""

import csv
import gzip
import io
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from off.models import MICRO_KEYS


DUMP_URL = 'https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz'

# CSV column names from the OFF schema (tab-separated).
COL_CODE = 'code'
COL_NAME = 'product_name'
COL_GENERIC = 'generic_name'
COL_BRANDS = 'brands'
COL_URL = 'url'
COL_ENERGY = 'energy-kcal_100g'
COL_PROTEIN = 'proteins_100g'
COL_CARBS = 'carbohydrates_100g'
COL_FAT = 'fat_100g'
COL_SAT_FAT = 'saturated-fat_100g'
COL_POLY_FAT = 'polyunsaturated-fat_100g'
COL_MONO_FAT = 'monounsaturated-fat_100g'
COL_TRANS_FAT = 'trans-fat_100g'
COL_CHOLESTEROL = 'cholesterol_100g'
COL_SODIUM = 'sodium_100g'
COL_POTASSIUM = 'potassium_100g'
COL_FIBER = 'fiber_100g'
COL_SUGARS = 'sugars_100g'
COL_VITAMIN_A = 'vitamin-a_100g'
COL_VITAMIN_C = 'vitamin-c_100g'
COL_CALCIUM = 'calcium_100g'
COL_IRON = 'iron_100g'

MICRO_COL_MAP = {
    'saturated_fat':      COL_SAT_FAT,
    'polyunsaturated_fat': COL_POLY_FAT,
    'monounsaturated_fat': COL_MONO_FAT,
    'trans_fat':          COL_TRANS_FAT,
    'cholesterol':        COL_CHOLESTEROL,
    'sodium':             COL_SODIUM,
    'potassium':          COL_POTASSIUM,
    'fiber':              COL_FIBER,
    'sugar':              COL_SUGARS,
    'vitamin_a':          COL_VITAMIN_A,
    'vitamin_c':          COL_VITAMIN_C,
    'calcium':            COL_CALCIUM,
    'iron':               COL_IRON,
}

BATCH_SIZE = 5_000
REQUIRED_COLUMNS = [COL_CODE, COL_NAME, COL_GENERIC, COL_BRANDS, COL_URL,
                    COL_ENERGY, COL_PROTEIN, COL_CARBS, COL_FAT] + list(MICRO_COL_MAP.values())

INSERT_SQL = """
    INSERT INTO off_product
        (barcode, name, brand, calories, protein_g, carbs_g, fat_g, micros_json, source_url, last_updated)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, strftime('%%Y-%%m-%%d %%H:%%M:%%S','now'))
"""

DROP_TRIGGERS = [
    "DROP TRIGGER IF EXISTS off_fts_ai",
    "DROP TRIGGER IF EXISTS off_fts_ad",
    "DROP TRIGGER IF EXISTS off_fts_au",
]

CREATE_TRIGGERS = [
    """
    CREATE TRIGGER off_fts_ai AFTER INSERT ON off_product BEGIN
        INSERT INTO off_product_fts(rowid, name) VALUES (new.id, new.name);
    END
    """,
    """
    CREATE TRIGGER off_fts_ad AFTER DELETE ON off_product BEGIN
        INSERT INTO off_product_fts(off_product_fts, rowid, name) VALUES('delete', old.id, old.name);
    END
    """,
    """
    CREATE TRIGGER off_fts_au AFTER UPDATE ON off_product BEGIN
        INSERT INTO off_product_fts(off_product_fts, rowid, name) VALUES('delete', old.id, old.name);
        INSERT INTO off_product_fts(rowid, name) VALUES (new.id, new.name);
    END
    """,
]


def _to_float(value):
    """Best-effort numeric parse, returns 0.0 on empty/unparseable."""
    if value is None or value == '':
        return 0.0
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0


def _row_to_record(row):
    """Convert a CSV dict-row to an INSERT tuple, or return None to skip."""
    barcode = (row.get(COL_CODE) or '').strip()
    if not barcode:
        return None

    name = (row.get(COL_NAME) or '').strip()
    if not name:
        name = (row.get(COL_GENERIC) or '').strip()
    if not name:
        return None

    # Skip rows with no usable nutrition data.
    cal = _to_float(row.get(COL_ENERGY))
    prot = _to_float(row.get(COL_PROTEIN))
    carbs = _to_float(row.get(COL_CARBS))
    fat = _to_float(row.get(COL_FAT))
    if cal == 0 and prot == 0 and carbs == 0 and fat == 0:
        return None

    brand = (row.get(COL_BRANDS) or '').strip().split(',')[0].strip()
    url = (row.get(COL_URL) or '').strip()

    micros = {}
    for key, col in MICRO_COL_MAP.items():
        value = _to_float(row.get(col))
        if value > 0:
            micros[key] = value
    micros_json = json.dumps(micros, separators=(',', ':'))

    return (barcode, name[:512], brand[:256], cal, prot, carbs, fat, micros_json, url)


class Command(BaseCommand):
    help = 'Download and import the Open Food Facts CSV dump into the off.sqlite3 DB.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--csv', default=None,
            help='Use a local gzipped CSV file instead of downloading.',
        )
        parser.add_argument(
            '--skip-download', action='store_true',
            help='Skip the download step (requires --csv to point to an existing file).',
        )
        parser.add_argument(
            '--vacuum', action='store_true',
            help='VACUUM the off DB after import (slower but compacts the file).',
        )
        parser.add_argument(
            '--limit', type=int, default=0,
            help='Stop after N rows (for testing). 0 = no limit.',
        )

    def handle(self, *args, **options):
        datasets_dir = Path(settings.DATASETS_DIR)
        datasets_dir.mkdir(parents=True, exist_ok=True)

        csv_path = self._resolve_csv(
            datasets_dir,
            options.get('csv'),
            skip_download=options.get('skip_download'),
        )

        self.stdout.write(self.style.SUCCESS(f'Importing from: {csv_path}'))
        imported, skipped, started = self._import_file(csv_path, options.get('limit', 0))

        elapsed = time.time() - started
        self.stdout.write(self.style.SUCCESS(
            f'Import complete: {imported:,} rows imported, {skipped:,} skipped, '
            f'{elapsed:.0f}s elapsed.'
        ))

        if options.get('vacuum'):
            self._vacuum()

    def _resolve_csv(self, datasets_dir, csv_arg, skip_download):
        if csv_arg:
            p = Path(csv_arg)
            if not p.exists():
                raise CommandError(f'CSV not found: {p}')
            return p
        target = datasets_dir / 'openfoodfacts.csv.gz'
        if skip_download:
            if not target.exists():
                raise CommandError(f'--skip-download given but {target} does not exist.')
            return target
        if target.exists():
            self.stdout.write(f'Reusing existing dump: {target}')
            return target
        self.stdout.write(f'Downloading {DUMP_URL} -> {target} ...')
        self.stdout.write('(this is ~0.9 GB and may take several minutes)')
        started = time.time()
        # Stream-save so we don't hold the whole file in memory.
        tmp = target.with_suffix('.gz.part')
        with urllib.request.urlopen(DUMP_URL, timeout=60) as resp, open(tmp, 'wb') as fh:
            total = int(resp.headers.get('Content-Length', 0))
            downloaded = 0
            chunk_size = 1024 * 1024  # 1 MB
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                if total:
                    pct = downloaded * 100 // total
                    self.stdout.write(f'\r  {downloaded:,}/{total:,} bytes ({pct}%)', ending='')
                else:
                    self.stdout.write(f'\r  {downloaded:,} bytes', ending='')
        os.replace(tmp, target)
        self.stdout.write('')
        self.stdout.write(f'Downloaded in {time.time() - started:.0f}s')
        return target

    def _import_file(self, csv_path, limit):
        started = time.time()
        imported = 0
        skipped = 0

        # OFF CSV has fields (product names, ingredient lists) larger than
        # the default 131072-byte csv module limit. Raise it.
        csv.field_size_limit(sys.maxsize)

        with connections['off'].cursor() as cur:
            # Drop FTS triggers so bulk inserts don't fire 3M trigger writes.
            for sql in DROP_TRIGGERS:
                cur.execute(sql)

            # Clear and rebuild in one transaction: if anything fails, ROLLBACK
            # restores the previous data.
            with transaction.atomic(using='off'):
                cur.execute('DELETE FROM off_product')
                cur.execute('DELETE FROM off_product_fts')
                self.stdout.write('Existing rows cleared. Streaming CSV ...')

                batch = []
                csv_started = time.time()

                with gzip.open(str(csv_path), 'rt', encoding='utf-8', errors='replace') as fh:
                    reader = csv.DictReader(fh, delimiter='\t')
                    for row in reader:
                        record = _row_to_record(row)
                        if record is None:
                            skipped += 1
                            continue
                        batch.append(record)
                        if len(batch) >= BATCH_SIZE:
                            cur.executemany(INSERT_SQL, batch)
                            imported += len(batch)
                            batch.clear()
                            self._report_progress(imported, skipped, csv_started)
                        if limit and imported >= limit:
                            break
                    if batch:
                        cur.executemany(INSERT_SQL, batch)
                        imported += len(batch)
                        batch.clear()
                        self._report_progress(imported, skipped, csv_started)

                # Rebuild FTS once — much faster than trigger-per-row.
                self.stdout.write('Rebuilding FTS5 index ...')
                cur.execute('INSERT INTO off_product_fts(rowid, name) SELECT id, name FROM off_product')
                for sql in CREATE_TRIGGERS:
                    cur.execute(sql)
                self.stdout.write('FTS5 rebuilt and triggers restored.')

        return imported, skipped, started

    def _report_progress(self, imported, skipped, started):
        if imported % 50_000 == 0:
            rate = imported / max(1, time.time() - started)
            self.stdout.write(
                f'  imported: {imported:,}  skipped: {skipped:,}  '
                f'({rate:.0f} rows/s)',
                ending='\n',
            )

    def _vacuum(self):
        self.stdout.write('VACUUMing off.sqlite3 ... (may take a minute)')
        # VACUUM cannot run inside a transaction.
        with connections['off'].cursor() as cur:
            cur.execute('VACUUM')
        self.stdout.write(self.style.SUCCESS('VACUUM done.'))
