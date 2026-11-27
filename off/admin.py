from django.contrib import admin

from off.models import GenericFood, OFFProduct


@admin.register(GenericFood)
class GenericFoodAdmin(admin.ModelAdmin):
    list_display = ('name', 'brand', 'default_amount', 'unit', 'calories', 'protein_g', 'carbs_g', 'fat_g')
    list_filter = ('unit',)
    search_fields = ('name', 'brand')
    ordering = ('name',)
    fieldsets = (
        (None, {
            'fields': ('name', 'brand'),
        }),
        ('Default serving', {
            'fields': ('default_amount', 'unit'),
        }),
        ('Macronutrients (per default serving)', {
            'fields': ('calories', 'protein_g', 'carbs_g', 'fat_g'),
        }),
        ('Micronutrients (JSON: per default serving)', {
            'fields': ('micros_json',),
            'description': 'JSON object, e.g. {"saturated_fat": 1.1, "fiber": 3.5, ...}. '
                           'Keys: saturated_fat, polyunsaturated_fat, monounsaturated_fat, trans_fat, '
                           'cholesterol, sodium, potassium, fiber, sugar, vitamin_a, vitamin_c, calcium, iron.',
        }),
    )


# OFFProduct is read-only in admin — it's bulk-managed by the import_off command.
@admin.register(OFFProduct)
class OFFProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'barcode', 'brand', 'calories')
    search_fields = ('name', 'barcode', 'brand')
    ordering = ('name',)
    readonly_fields = ('barcode', 'name', 'brand', 'calories', 'protein_g', 'carbs_g',
                       'fat_g', 'micros_json', 'source_url', 'last_updated')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
