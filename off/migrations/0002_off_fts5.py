"""
Add FTS5 full-text index on off_product(name).

Uses an "external content" table so the FTS index doesn't duplicate the
name column. Triggers keep the index in sync with inserts/updates/deletes
on off_product. The bulk importer (import_off command) drops these
triggers during a full re-import and rebuilds the FTS via
`INSERT INTO off_product_fts(rowid, name) SELECT id, name FROM off_product;`
for speed.

Hints={model_name='offproduct'} routes the migration to the `off` DB
(see off.db_router.OffRouter.allow_migrate).
"""

from django.db import migrations


FTS_CREATE = """
CREATE VIRTUAL TABLE IF NOT EXISTS off_product_fts USING fts5(
    name,
    content='off_product',
    content_rowid='id',
    tokenize='porter unicode61'
);
"""

TRIGGERS_CREATE = """
CREATE TRIGGER IF NOT EXISTS off_fts_ai AFTER INSERT ON off_product BEGIN
    INSERT INTO off_product_fts(rowid, name) VALUES (new.id, new.name);
END;
CREATE TRIGGER IF NOT EXISTS off_fts_ad AFTER DELETE ON off_product BEGIN
    INSERT INTO off_product_fts(off_product_fts, rowid, name) VALUES('delete', old.id, old.name);
END;
CREATE TRIGGER IF NOT EXISTS off_fts_au AFTER UPDATE ON off_product BEGIN
    INSERT INTO off_product_fts(off_product_fts, rowid, name) VALUES('delete', old.id, old.name);
    INSERT INTO off_product_fts(rowid, name) VALUES (new.id, new.name);
END;
"""

DROP_ALL = """
DROP TRIGGER IF EXISTS off_fts_au;
DROP TRIGGER IF EXISTS off_fts_ad;
DROP TRIGGER IF EXISTS off_fts_ai;
DROP TABLE IF EXISTS off_product_fts;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('off', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FTS_CREATE + '\n' + TRIGGERS_CREATE,
            reverse_sql=DROP_ALL,
            hints={'model_name': 'offproduct'},
        ),
    ]
