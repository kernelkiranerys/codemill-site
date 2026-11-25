from django import template
from django.conf import settings
from django.utils.safestring import mark_safe
import qrcode
import io
from qrcode.image.svg import SvgPathImage

register = template.Library()


@register.simple_tag
def signal_qr():
    """Render the Signal contact URL as an inline SVG QR code."""
    url = settings.BRAND.get('SIGNAL_URL', '')
    if not url:
        return ''
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    svg = buf.getvalue().decode('utf-8')
    # Strip the XML declaration so it inlines cleanly in HTML.
    if svg.startswith('<?xml'):
        svg = svg.split('?>', 1)[1]
    return mark_safe(svg)
