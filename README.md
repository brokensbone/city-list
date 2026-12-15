# City List

Places I like in Leeds: the ones still open, the ones I'd like to try, and the
much-missed ones that have gone.

The data is the point. The code is only here to make adding easy and looking
pleasant.

The home page shows current and past spots on a map. Search names, notes and
locations, or use the Food and Drink buttons to show either category. Old adds
past spots and closed places, in grey; without it only current spots show.
Places still to try are drawn as a ring instead of a filled pin. Open
Places to select a location or find places without coordinates. Labels appear
where there is room. The map uses OpenStreetMap tiles and needs an internet
connection.

On an iPhone, open the site in Safari and use Share → Add to Home Screen to
launch it as a standalone app without Safari's address bar. The map and place
data still need a network connection.

## Data

- **Place**: the thing I like. A name, whether it's for `food`, `drink` or both,
  whether I've `visited` yet, an optional `heads_up` ("Closed on Wednesdays!")
  and a free-text `note`. Only the name is required.
- **Spot**: where a place is or was, with an optional pin and rough years. When
  a place moves it stays the same place and gains a new spot. A place with no
  current spot is closed; its old spots stay, so you can still see where it was.
- **Related**: a loose link between two places with a free-text reason.

## Adding places

Places are added by asking an LLM agent, which uses the JSON API. `GET /api/`
describes every endpoint and field. `skills/city-list/SKILL.md` tells an agent
how to use it.

```bash
curl -s localhost:8000/api/places/ -H 'Content-Type: application/json' \
  -d '{"name": "North Bar", "drink": true, "where": "New Briggate"}'
curl -s 'localhost:8000/api/places/?q=briggate'
```

The Django admin at `/admin/` is there for fixing things by hand. A spot's own
page has a map for setting the pin.

There is no auth on the API. It is meant to run on a home network, not the
public internet.

## Running it

```bash
docker compose up --build
docker compose exec web python manage.py createsuperuser   # for the admin
```

Or without containers, against any Postgres (settings come from the
`POSTGRES_*` environment variables):

```bash
cd src
uv run python manage.py migrate
uv run python manage.py runserver
```

## Deployment

It runs on the home lab, on `partridge` next to PostgreSQL. `flake.nix`
builds what the lab repo runs: `api` (gunicorn, with the admin's static files
collected at build time and served by WhiteNoise), and `manage` for
`manage.py` commands. The NixOS side lives in the lab repo.

When the tests pass on `main`, the "Open Lab Deploy PR" workflow opens a pull
request in the lab repo that moves it to the new commit. Merging that pull
request is the deploy. The workflow needs a `LAB_REPO_TOKEN` secret that can
write to the lab repo.

## Checks

```bash
uv run ruff check . && uv run ruff format --check .
cd src && uv run python manage.py test
```

Both run in GitHub Actions on pull requests.
