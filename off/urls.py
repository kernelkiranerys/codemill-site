from django.urls import path

from off import views


urlpatterns = [
    path('register/', views.register_uid, name='register_uid'),
    path('search/', views.off_search, name='off_search'),
    path('product/<str:barcode>/', views.off_product, name='off_product'),
]
