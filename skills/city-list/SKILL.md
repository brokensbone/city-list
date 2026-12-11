---
name: city-list
description: Add to and look things up in Ed's list of places he likes in Leeds (restaurants, bars, shops; open, closed and yet to visit) through its JSON API. Use when Ed mentions a place he likes, wants to try, or misses, says somewhere has moved or closed, or asks where to go or "what was that place".
---

# City List

The API lives at `$CITY_LIST_URL` (for example `http://citylist.lan:8000`). It
has no auth. `GET $CITY_LIST_URL/api/` returns the full list of endpoints and
fields; read it once before your first write.

```bash
curl -s "$CITY_LIST_URL/api/places/?q=north+bar"
curl -s "$CITY_LIST_URL/api/places/" -H 'Content-Type: application/json' \
  -d '{"name": "North Bar", "drink": true, "where": "New Briggate"}'
```

## Rules

- **Search first.** Before adding, moving or closing, search for the place so
  you act on the existing entry and don't create a duplicate.
- **Only the name is required.** Never invent a year, a pin or a note. Leave
  out what Ed didn't say and you can't verify.
- **A move is not a new place.** Use `move` so the place keeps its history.
- **Places that have gone are welcome.** Add them with `closed: true`, plus
  `closed_year` if Ed gave one. A rough `where` ("where the Pret is now on
  Albion Street") is better than nothing.
- **Pins.** Look up coordinates for places that still exist when you can. If
  you are not confident you have the right branch or building, leave the pin
  off and say so.
- **Wishlist.** Places Ed has not been to yet get `visited: false`.
- **Many at once is fine.** Ed may list a dozen places in one message. Add
  them all, then report.

## Reporting back

After writing, say in one line per place what you did and what you matched:
name, where, and whether it has a pin. Mention anything you left out or were
unsure of, so a wrong match gets noticed.
