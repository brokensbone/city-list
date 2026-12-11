"""JSON API. No auth: it is meant for an LLM agent on the home LAN."""

import json
from functools import wraps

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .models import Place, Related, Spot

PLACE_FIELDS = ["name", "food", "drink", "visited", "heads_up", "note"]
SPOT_FIELDS = ["where", "lat", "lng", "from_year", "to_year", "current"]

INDEX = {
    "about": (
        "Places Ed likes in Leeds, open and gone. A place keeps its identity when it "
        "moves: each location is a spot. A place is open if it has a current spot. "
        "Search before adding. Only name is required; leave out anything unknown."
    ),
    "place_fields": {
        "name": "required",
        "food": "bool: you would go here to eat",
        "drink": "bool: you would go here for a drink (both can be true)",
        "visited": "bool, default true; false means would like to try",
        "heads_up": 'short warning, e.g. "Closed on Wednesdays!"',
        "note": "free text: why it is liked, memories, what it became",
    },
    "spot_fields": {
        "where": "street or area, loose",
        "lat": "optional, with lng; a rough pin is fine for places long gone",
        "lng": "optional, with lat",
        "from_year": "optional",
        "to_year": "optional; giving it makes the spot not current",
        "current": "bool: the place is here now",
    },
    "endpoints": {
        "GET /api/places/": (
            "List. Filters: q (every word must match name, note, heads_up or a "
            "spot's where, past spots included), open, visited, food, drink "
            "(true/false)."
        ),
        "POST /api/places/": (
            "Add. Place fields plus where, lat, lng, from_year for its first spot. "
            "For a place already gone send closed: true and, if known, closed_year. "
            "Returns 409 with the existing places if the name is taken; send "
            "force: true to add anyway."
        ),
        "GET /api/places/<id>/": "One place with its spots and related places.",
        "PATCH /api/places/<id>/": "Edit place fields, e.g. visited: true.",
        "DELETE /api/places/<id>/": "Delete the place and its spots.",
        "POST /api/places/<id>/move/": (
            "It moved: where and/or lat+lng, optional year. Ends the current spot "
            "and starts a new one. Also reopens a closed place somewhere new."
        ),
        "POST /api/places/<id>/close/": (
            "It closed: optional year. On a place already closed with no year, "
            "this records the year."
        ),
        "POST /api/places/<id>/spots/": (
            "Add a past spot, e.g. an earlier location. Not current unless you "
            "send current: true; use move for a new location."
        ),
        "PATCH /api/spots/<id>/": "Fix a spot. current: true undoes a close.",
        "DELETE /api/spots/<id>/": "Remove a spot.",
        "POST /api/places/<id>/relate/": (
            "Link to another place: to (place id), reason (free text)."
        ),
        "DELETE /api/related/<id>/": "Remove a link.",
    },
}


class ApiError(Exception):
    def __init__(self, message, status=400, **extra):
        self.payload = {"error": message, **extra}
        self.status = status


def _reject_constant(name):
    raise ValueError(f"{name} is not allowed")


def api(*methods):
    def decorator(view):
        @csrf_exempt
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                return JsonResponse(
                    {"error": f"Use {' or '.join(methods)}. See GET /api/."}, status=405
                )
            data = {}
            if request.method in ("POST", "PATCH") and request.body.strip():
                try:
                    data = json.loads(request.body, parse_constant=_reject_constant)
                except (ValueError, RecursionError):
                    return JsonResponse(
                        {"error": "The body is not valid JSON."}, status=400
                    )
                if not isinstance(data, dict):
                    return JsonResponse({"error": "Send a JSON object."}, status=400)
            try:
                with transaction.atomic():
                    return view(request, data, *args, **kwargs)
            except ApiError as e:
                return JsonResponse(e.payload, status=e.status)
            except ValidationError as e:
                detail = (
                    e.message_dict if hasattr(e, "error_dict") else {"": e.messages}
                )
                return JsonResponse(
                    {"error": "Invalid data.", "fields": detail}, status=400
                )

        return wrapper

    return decorator


def take(data, allowed):
    """Check that data has only the allowed keys, so a typo is not silently dropped."""
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise ApiError(
            f"Unknown field(s): {', '.join(unknown)}. Allowed: {', '.join(allowed)}."
        )
    return data


def convert(field, value):
    if isinstance(field, (models.CharField, models.TextField)):
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValidationError("Must be text.")
        return value.strip()
    if value == "":
        value = None
    if isinstance(value, (list, dict)):
        raise ValidationError("Must be a single value.")
    try:
        return field.to_python(value)
    except OverflowError:
        raise ValidationError("Number is out of range.") from None


def assign(obj, values):
    # Convert here, not in full_clean: that leaves a bad raw value on the object,
    # which then breaks the model's own clean() and save() with a 500.
    errors = {}
    for name, value in values.items():
        try:
            setattr(obj, name, convert(obj._meta.get_field(name), value))
        except ValidationError as e:
            errors[name] = e.messages
    if errors:
        raise ValidationError(errors)
    obj.full_clean()
    obj.save()
    return obj


def assign_spot(spot, values):
    values = dict(values)
    # Each of these implies the other, so a caller need only send one.
    if values.get("to_year") is not None and "current" not in values:
        values["current"] = False
    if values.get("current") is True and "to_year" not in values:
        values["to_year"] = None
    return assign(spot, values)


def pick(data, names):
    return {name: data[name] for name in names if name in data}


def places():
    return Place.objects.prefetch_related(
        "spots", "links_out__to_place", "links_in__from_place"
    )


def get_place(pk):
    place = places().filter(pk=pk).first()
    if place is None:
        raise ApiError(f"No place with id {pk}.", status=404)
    return place


def get_spot(pk):
    spot = Spot.objects.filter(pk=pk).first()
    if spot is None:
        raise ApiError(f"No spot with id {pk}.", status=404)
    return spot


def spot_json(spot):
    return {"id": spot.id, **{name: getattr(spot, name) for name in SPOT_FIELDS}}


def place_json(place):
    related = [
        {
            "id": link.id,
            "place": link.to_place_id,
            "name": link.to_place.name,
            "reason": link.reason,
        }
        for link in place.links_out.all()
    ] + [
        {
            "id": link.id,
            "place": link.from_place_id,
            "name": link.from_place.name,
            "reason": link.reason,
        }
        for link in place.links_in.all()
    ]
    return {
        "id": place.id,
        **{name: getattr(place, name) for name in PLACE_FIELDS},
        "open": place.is_open,
        "spots": [spot_json(spot) for spot in place.spots.all()],
        "related": related,
    }


def place_response(pk, status=200):
    return JsonResponse(place_json(get_place(pk)), status=status)


def bool_param(request, name):
    raw = request.GET.get(name)
    if raw is None:
        return None
    if raw.lower() in ("true", "1", "yes"):
        return True
    if raw.lower() in ("false", "0", "no"):
        return False
    raise ApiError(f"{name} must be true or false.")


@api("GET")
def index(request, data):
    return JsonResponse(INDEX)


@api("GET", "POST")
def place_list(request, data):
    if request.method == "POST":
        return create_place(data)

    known = {"q", "open", "visited", "food", "drink"}
    unknown = sorted(set(request.GET) - known)
    if unknown:
        raise ApiError(f"Unknown filter(s): {', '.join(unknown)}.")

    found = places()
    for word in request.GET.get("q", "").split():
        found = found.filter(
            Q(name__icontains=word)
            | Q(note__icontains=word)
            | Q(heads_up__icontains=word)
            | Q(spots__where__icontains=word)
        )
    for name in ("visited", "food", "drink"):
        value = bool_param(request, name)
        if value is not None:
            found = found.filter(**{name: value})
    is_open = bool_param(request, "open")
    if is_open is True:
        found = found.filter(spots__current=True)
    elif is_open is False:
        found = found.exclude(spots__current=True)
    return JsonResponse({"places": [place_json(p) for p in found.distinct()]})


def create_place(data):
    first_spot = ["where", "lat", "lng", "from_year"]
    take(data, PLACE_FIELDS + first_spot + ["closed", "closed_year", "force"])
    closed = data.get("closed", False)
    force = data.get("force", False)
    if not isinstance(closed, bool) or not isinstance(force, bool):
        raise ApiError("closed and force must be true or false.")
    closed_year = data.get("closed_year")
    if closed_year is not None:
        if "closed" in data and not closed:
            raise ApiError("closed_year was given but closed is false.")
        closed = True

    name = data.get("name")
    if isinstance(name, str) and not force:
        existing = places().filter(name__iexact=name.strip())
        if existing:
            raise ApiError(
                "A place with this name already exists. Edit it, or send "
                "force: true if this is a different place.",
                status=409,
                existing=[place_json(p) for p in existing],
            )

    place = assign(Place(), pick(data, PLACE_FIELDS))
    spot_values = {"current": not closed, "to_year": closed_year}
    assign(Spot(place=place), {**spot_values, **pick(data, first_spot)})
    return place_response(place.pk, status=201)


@api("GET", "PATCH", "DELETE")
def place_detail(request, data, pk):
    place = get_place(pk)
    if request.method == "PATCH":
        assign(place, take(data, PLACE_FIELDS))
        return place_response(pk)
    if request.method == "DELETE":
        place.delete()
        return JsonResponse({"deleted": pk})
    return JsonResponse(place_json(place))


def end_current_spots(place, year):
    for spot in place.spots.all():
        if spot.current:
            assign(spot, {"current": False, "to_year": year})


@api("POST")
def place_move(request, data, pk):
    place = get_place(pk)
    take(data, ["where", "lat", "lng", "year"])
    where = data.get("where")
    has_where = isinstance(where, str) and where.strip()
    if not (has_where or data.get("lat") is not None):
        raise ApiError("Say where it moved to: where, or lat and lng.")
    year = data.get("year")
    end_current_spots(place, year)
    values = pick(data, ["where", "lat", "lng"])
    assign(Spot(place=place), {**values, "from_year": year})
    return place_response(pk)


@api("POST")
def place_close(request, data, pk):
    place = get_place(pk)
    take(data, ["year"])
    year = data.get("year")
    if place.is_open:
        end_current_spots(place, year)
        return place_response(pk)
    # Often the year turns up after the closure was recorded.
    undated = [spot for spot in place.spots.all() if spot.to_year is None]
    if year is None or not undated:
        raise ApiError(
            f"{place.name} is already closed. To change when, PATCH its spot's "
            "to_year.",
            status=409,
        )
    assign(undated[0], {"to_year": year})
    return place_response(pk)


@api("POST")
def place_spots(request, data, pk):
    place = get_place(pk)
    # A new current location comes from move, so this is for past ones.
    values = {"current": False, **take(data, SPOT_FIELDS)}
    assign_spot(Spot(place=place), values)
    return place_response(pk, status=201)


@api("PATCH", "DELETE")
def spot_detail(request, data, pk):
    spot = get_spot(pk)
    if request.method == "DELETE":
        spot.delete()
    else:
        assign_spot(spot, take(data, SPOT_FIELDS))
    return place_response(spot.place_id)


@api("POST")
def place_relate(request, data, pk):
    place = get_place(pk)
    take(data, ["to", "reason"])
    to = data.get("to")
    if not isinstance(to, int) or isinstance(to, bool):
        raise ApiError("to must be the id of another place.")
    other = get_place(to)
    link = Related.objects.filter(
        Q(from_place=place, to_place=other) | Q(from_place=other, to_place=place)
    ).first() or Related(from_place=place, to_place=other)
    assign(link, pick(data, ["reason"]))
    return place_response(pk)


@api("DELETE")
def related_detail(request, data, pk):
    link = Related.objects.filter(pk=pk).first()
    if link is None:
        raise ApiError(f"No link with id {pk}.", status=404)
    place_id = link.from_place_id
    link.delete()
    return place_response(place_id)
