from django.urls import path

from . import api

urlpatterns = [
    path("", api.index),
    path("places/", api.place_list),
    path("places/<int:pk>/", api.place_detail),
    path("places/<int:pk>/move/", api.place_move),
    path("places/<int:pk>/close/", api.place_close),
    path("places/<int:pk>/spots/", api.place_spots),
    path("places/<int:pk>/relate/", api.place_relate),
    path("spots/<int:pk>/", api.spot_detail),
    path("related/<int:pk>/", api.related_detail),
]
