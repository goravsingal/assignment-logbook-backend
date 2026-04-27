from django.urls import path
from . import views

urlpatterns = [
    path('trip/', views.plan_trip, name='plan_trip'),
    path('autocomplete/', views.location_autocomplete, name='location_autocomplete'),
]
