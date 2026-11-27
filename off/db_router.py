"""
Database router for the `off` app.

OFFProduct goes to a separate SQLite DB (off.sqlite3) so the 3M-row
import doesn't bloat the main site DB. GenericFood stays on default
so it is editable via Django admin (auth/contenttypes live on default).
"""


class OffRouter:
    def db_for_read(self, model, **hints):
        if model._meta.app_label == 'off' and model.__name__ == 'OFFProduct':
            return 'off'
        return None

    def db_for_write(self, model, **hints):
        if model._meta.app_label == 'off' and model.__name__ == 'OFFProduct':
            return 'off'
        return None

    def allow_relation(self, obj1, obj2, **hints):
        # Allow relations within the same DB. OFF data is self-contained,
        # so no cross-DB FKs exist in our schema.
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label == 'off':
            if model_name == 'offproduct':
                return db == 'off'
            # GenericFood and any other off-app models live on default.
            return db == 'default'
        return None
