"""
Models for the Open Food Facts data mirror.

OFFProduct lives in a separate SQLite DB (off.sqlite3) to keep the main
site DB small. The CSV import populates it nightly via the
`import_off` management command. GenericFood lives in the default
(site) DB so the operator can edit it through Django admin.
"""

from django.db import models


# JSON keys used for micronutrients — matches FoodPal's CustomFoodEntity
# microsJson format (snake_case, see Android MicroNutrientKeys) so the
# Android client can consume responses directly.
MICRO_KEYS = [
    'saturated_fat', 'polyunsaturated_fat', 'monounsaturated_fat', 'trans_fat',
    'cholesterol', 'sodium', 'potassium', 'fiber', 'sugar',
    'vitamin_a', 'vitamin_c', 'calcium', 'iron',
]


class OFFProduct(models.Model):
    """
    A single product from the Open Food Facts CSV dump.
    All nutrient values are per 100 g/ml (the unit OFF uses).
    Stored in `off.sqlite3`.
    """
    barcode = models.CharField(max_length=64, db_index=True, unique=True)
    name = models.CharField(max_length=512)
    brand = models.CharField(max_length=256, blank=True, default='')
    calories = models.FloatField(default=0.0)        # energy-kcal_100g
    protein_g = models.FloatField(default=0.0)
    carbs_g = models.FloatField(default=0.0)
    fat_g = models.FloatField(default=0.0)
    micros_json = models.TextField(blank=True, default='{}')  # JSON: {key: value_per_100g}
    source_url = models.URLField(blank=True, default='')
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'off_product'
        indexes = [
            models.Index(fields=['name']),
        ]

    def __str__(self):
        return f'{self.name} ({self.barcode})'


class GenericFood(models.Model):
    """
    Operator-curated generic foods (e.g. 'apple', 'cooked brown rice')
    shown alongside OFF search results. Stored in the default site DB
    so it is editable via Django admin.
    All nutrient values are per the unit/amount given.
    """
    name = models.CharField(max_length=256, unique=True)
    brand = models.CharField(max_length=256, blank=True, default='')
    default_amount = models.FloatField(default=100.0)
    unit = models.CharField(max_length=16, default='g')  # g, kg, ml, litre, oz, lbs, floz, piece
    calories = models.FloatField(default=0.0)
    protein_g = models.FloatField(default=0.0)
    carbs_g = models.FloatField(default=0.0)
    fat_g = models.FloatField(default=0.0)
    micros_json = models.TextField(blank=True, default='{}')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'generic_food'
        ordering = ['name']

    def __str__(self):
        return self.name


class InstalledApp(models.Model):
    """
    A registered FoodPal app install. Each install generates a UUID on
    first launch and registers it here. The UID is sent on every subsequent
    request and is used for per-install rate limiting.
    Stored in the default site DB (small table, needs admin/auth on same DB).
    """
    uid = models.CharField(max_length=64, unique=True, db_index=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    request_count = models.BigIntegerField(default=0)

    class Meta:
        db_table = 'installed_app'

    def __str__(self):
        return f'{self.uid[:8]}… (requests: {self.request_count})'
