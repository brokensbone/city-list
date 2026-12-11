from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

YEAR_VALIDATORS = [MinValueValidator(1800), MaxValueValidator(2200)]


class Place(models.Model):
    """Somewhere I like, or would like to try. It keeps its identity when it moves."""

    name = models.CharField(max_length=255)
    food = models.BooleanField(default=False)
    drink = models.BooleanField(default=False)
    visited = models.BooleanField(
        default=True, help_text="Untick for places I would like to try."
    )
    heads_up = models.CharField(
        max_length=255, blank=True, help_text='e.g. "Closed on Wednesdays!"'
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_open(self):
        return any(spot.current for spot in self.spots.all())


class Spot(models.Model):
    """Where a place is or was. A move ends one spot and starts another."""

    place = models.ForeignKey(Place, on_delete=models.CASCADE, related_name="spots")
    where = models.CharField(
        max_length=255, blank=True, help_text="Street or area, as loose as you like."
    )
    lat = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    lng = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    from_year = models.IntegerField(null=True, blank=True, validators=YEAR_VALIDATORS)
    to_year = models.IntegerField(null=True, blank=True, validators=YEAR_VALIDATORS)
    # Separate from to_year because I often know a place has gone but not when.
    current = models.BooleanField(
        default=True, help_text="The place is here now. Untick when it moves or closes."
    )

    class Meta:
        ordering = ["-current", models.F("to_year").desc(nulls_last=True), "-id"]

    def __str__(self):
        return f"{self.place.name} @ {self.where or 'somewhere'}"

    def clean(self):
        errors = {}
        if (self.lat is None) != (self.lng is None):
            errors["lat"] = "Give both lat and lng, or neither."
        if self.current and self.to_year is not None:
            errors["to_year"] = "A current spot cannot have a to_year."
        if (
            self.from_year is not None
            and self.to_year is not None
            and self.to_year < self.from_year
        ):
            errors["to_year"] = "to_year is before from_year."
        if errors:
            raise ValidationError(errors)


class Related(models.Model):
    """A loose link between two places: same owners, became, sister venue."""

    from_place = models.ForeignKey(
        Place, on_delete=models.CASCADE, related_name="links_out"
    )
    to_place = models.ForeignKey(
        Place, on_delete=models.CASCADE, related_name="links_in"
    )
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name_plural = "related places"

    def __str__(self):
        return f"{self.from_place} ↔ {self.to_place}"

    def clean(self):
        if self.from_place_id and self.from_place_id == self.to_place_id:
            raise ValidationError("A place cannot be related to itself.")
