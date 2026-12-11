from django.contrib import admin

from .models import Place, Related, Spot


class SpotInline(admin.TabularInline):
    model = Spot
    extra = 1
    # The spot's own page has the map for setting the pin.
    show_change_link = True


class RelatedInline(admin.TabularInline):
    model = Related
    fk_name = "from_place"
    extra = 0
    autocomplete_fields = ["to_place"]


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "food", "drink", "visited", "is_open", "heads_up")
    list_filter = ("food", "drink", "visited")
    search_fields = ("name", "note", "heads_up", "spots__where")
    inlines = [SpotInline, RelatedInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("spots")

    @admin.display(boolean=True, description="open")
    def is_open(self, place):
        return place.is_open


@admin.register(Spot)
class SpotAdmin(admin.ModelAdmin):
    list_display = ("place", "where", "from_year", "to_year", "current")
    list_filter = ("current",)
    search_fields = ("place__name", "where")
    autocomplete_fields = ["place"]
    change_form_template = "admin/places/spot/change_form.html"

    class Media:
        css = {"all": ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",)}
        js = ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",)
