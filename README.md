# City List

Places I like in Leeds: the ones still open, the ones I'd like to try, and the
much-missed ones that have gone.

The data is the point. The code is only here to make adding easy and looking
pleasant.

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

## Checks

```bash
uv run ruff check . && uv run ruff format --check .
cd src && uv run python manage.py test
```

Both run in GitHub Actions on pull requests.
