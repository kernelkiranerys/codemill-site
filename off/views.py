"""
JSON views for the Open Food Facts search service.

Endpoints
---------
POST /api/off/register/
    Register a per-install UID. Body: {"uid": "<uuid>"}.
    Must include X-Api-Key header. Returns 200 on success.

GET /api/off/search/?q=<query>&limit=<n>
    Search OFF products by name (via FTS5) plus generic_foods table (ILIKE).
    Must include X-Api-Key + X-Uid headers. Rate-limited per-UID and per-IP.

GET /api/off/product/<barcode>/
    Fetch a single product by its OFF barcode.
    Must include X-Api-Key + X-Uid headers. Rate-limited per-UID and per-IP.

All endpoints are read-only (GET/POST-register only). No writes to the
OFF database happen via HTTP — only via the import_off CLI command.

Response shape (per search result):
    {
        "type": "off" | "generic",
        "barcode": "5012345678900",
        "name": "Porridge Oats",
        "brand": "Quaker",
        "calories": 379.0,
        "protein_g": 13.0,
        "carbs_g": 68.0,
        "fat_g": 7.0,
        "micros": { "saturated_fat": 1.1, ... },
        "url": "https://world.openfoodfacts.org/product/5012345678900"
    }
"""

import json
import uuid

from django.db import connections
from django.db.models import F
from django.http import JsonResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from off.decorators import require_api_key
from off.models import OFFProduct, GenericFood, InstalledApp
from off.rate_limit import check_rate_limit


FTS_QUERY = """
    SELECT p.id, p.barcode, p.name, p.brand,
           p.calories, p.protein_g, p.carbs_g, p.fat_g, p.micros_json,
           bm25(off_product_fts) AS rank
    FROM off_product_fts f
    JOIN off_product p ON p.id = f.rowid
    WHERE off_product_fts MATCH %s
    ORDER BY rank
    LIMIT %s
"""


def _sanitise_fts(query):
    tokens = []
    for raw in query.split():
        cleaned = ''.join(c for c in raw if c.isalnum() or c == '-')
        if cleaned:
            tokens.append(f'"{cleaned}"*')
    return ' '.join(tokens)


def _parse_micros(raw):
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _off_result(row):
    return {
        'type': 'off',
        'barcode': row[1],
        'name': row[2],
        'brand': row[3] or '',
        'calories': row[4] or 0.0,
        'protein_g': row[5] or 0.0,
        'carbs_g': row[6] or 0.0,
        'fat_g': row[7] or 0.0,
        'micros': _parse_micros(row[8]),
        'url': f'https://world.openfoodfacts.org/product/{row[1]}',
    }


def _generic_result(gf):
    return {
        'type': 'generic',
        'barcode': '',
        'name': gf.name,
        'brand': gf.brand,
        'calories': gf.calories,
        'protein_g': gf.protein_g,
        'carbs_g': gf.carbs_g,
        'fat_g': gf.fat_g,
        'micros': _parse_micros(gf.micros_json),
        'url': '',
    }


def _get_client_ip(request):
    """Get the real client IP, accounting for Caddy's X-Forwarded-For."""
    xff = request.headers.get('X-Forwarded-For', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def _enforce_rate_limits(request):
    """
    Checks both UID and IP rate limits.
    Returns None if OK, or (JsonResponse, status_code) if rate limited.
    """
    uid = request.headers.get('X-Uid', '')
    ip = _get_client_ip(request)

    # Rate limit by UID (primary).
    if uid:
        ok, retry = check_rate_limit(f'uid:{uid}')
        if not ok:
            resp = JsonResponse(
                {'error': 'Rate limit exceeded. Try again in a moment.'},
                status=429,
            )
            resp['Retry-After'] = str(retry or 60)
            return resp

    # Rate limit by IP (backstop — catches spoofed/missing UIDs).
    ok, retry = check_rate_limit(f'ip:{ip}')
    if not ok:
        resp = JsonResponse(
            {'error': 'Rate limit exceeded for your IP. Try again in a moment.'},
            status=429,
        )
        resp['Retry-After'] = str(retry or 60)
        return resp

    # Update request count on the InstalledApp record (best-effort, non-blocking).
    if uid:
        InstalledApp.objects.filter(uid=uid).update(
            request_count=F('request_count') + 1,
        )

    return None


@csrf_exempt
@require_POST
@require_api_key
def register_uid(request):
    """Register a per-install UID. Called by the app on first launch."""
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Invalid JSON body'}, status=400)

    uid = body.get('uid', '').strip()
    if not uid or len(uid) > 64:
        return JsonResponse({'error': 'Invalid UID'}, status=400)

    # Validate it looks like a UUID (not strictly required, but catches junk).
    try:
        uuid.UUID(uid)
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'UID must be a valid UUID'}, status=400)

    obj, created = InstalledApp.objects.get_or_create(
        uid=uid,
        defaults={'request_count': 0},
    )
    if not created:
        # Touch last_seen on re-registration.
        obj.save()

    return JsonResponse({'status': 'ok', 'uid': uid})


@require_GET
@require_api_key
def off_search(request):
    q = request.GET.get('q', '').strip()
    try:
        limit = max(1, min(50, int(request.GET.get('limit', '20'))))
    except ValueError:
        limit = 20

    if not q:
        return JsonResponse({'query': q, 'results': []})

    # Enforce UID + IP rate limits.
    rl = _enforce_rate_limits(request)
    if rl is not None:
        return rl

    results = []

    fts_expr = _sanitise_fts(q)
    if fts_expr:
        with connections['off'].cursor() as cur:
            cur.execute(FTS_QUERY, [fts_expr, limit])
            for row in cur.fetchall():
                results.append(_off_result(row))

    remaining = limit - len(results)
    if remaining > 0:
        for gf in GenericFood.objects.filter(name__icontains=q)[:remaining]:
            results.append(_generic_result(gf))

    return JsonResponse({'query': q, 'results': results})


@require_GET
@require_api_key
def off_product(request, barcode):
    """Fetch a single OFF product by its barcode."""
    # Enforce UID + IP rate limits.
    rl = _enforce_rate_limits(request)
    if rl is not None:
        return rl

    try:
        product = OFFProduct.objects.using('off').get(barcode=barcode)
    except OFFProduct.DoesNotExist:
        raise Http404('Product not found')

    return JsonResponse({
        'type': 'off',
        'barcode': product.barcode,
        'name': product.name,
        'brand': product.brand,
        'calories': product.calories,
        'protein_g': product.protein_g,
        'carbs_g': product.carbs_g,
        'fat_g': product.fat_g,
        'micros': _parse_micros(product.micros_json),
        'url': f'https://world.openfoodfacts.org/product/{product.barcode}',
        'last_updated': product.last_updated.isoformat(),
    })
