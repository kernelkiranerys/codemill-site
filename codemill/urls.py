from django.contrib import admin
from django.urls import path, include

from website import views

# Admin URL is intentionally not /admin/ — slows down automated scanners.
# Override via env DJANGO_ADMIN_URL on the server if you want a different path.
import os
ADMIN_URL = os.environ.get('DJANGO_ADMIN_URL', 'staff-control/')

urlpatterns = [
    path(f'{ADMIN_URL}/', admin.site.urls),
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('projects/foodpal/', views.foodpal, name='foodpal'),
    path('projects/meshtastic-tui/', views.meshtastic_tui, name='meshtastic_tui'),
    path('blog/', views.blog_index, name='blog_index'),
    path('blog/<slug:slug>/', views.blog_detail, name='blog_detail'),
    # Open Food Facts search service (consumed by the FoodPal Android app)
    path('api/off/', include('off.urls')),
]
