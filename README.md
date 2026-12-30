# mountain-buddy-data

Erzeugt die offenen Karten-, Routing- und Geländedaten für die App Mountain Buddy und lädt sie nach Cloudflare R2. Pilotgebiet: Spitzingsee und Schliersee, Skitouren.

## Datensätze

| Datensatz | Dateien | Aktualisierung |
| --- | --- | --- |
| `map` | `map.pmtiles` (Vektorkarte), `skitours.geojson` (Tourenliste), `routing.tar` (Valhalla) | Montags automatisch und bei jeder Änderung auf `main` |
| `terrain` | `terrain-data.pmtiles` (Neigung und Exposition als Zahlen), `slope-classes.pmtiles` (Hangneigung als Bild), `*.hgt.gz` (Höhen für Valhalla) | Von Hand unter Actions › Terrain data |

Die App liest zuerst `pilot/<datensatz>/manifest.json`. Dort stehen Version, Dateipfade (relativ zum Manifest), Größe, SHA-256 und die nötige Namensnennung. Das Manifest wird immer zuletzt hochgeladen. Die drei neuesten Versionen bleiben erhalten.

`terrain-data.pmtiles`: Rot = Hangneigung in Grad, Grün = Exposition in 2-Grad-Schritten (0 = Nord, im Uhrzeigersinn), Alpha 0 = unbekannt.

## Einrichtung

Unter Settings › Secrets and variables › Actions werden vier Secrets gebraucht: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` und `R2_BUCKET`. Der R2-Token braucht „Object Read & Write“ nur für diesen Bucket.

GitHub schaltet Zeitpläne in öffentlichen Repositories nach 60 Tagen ohne Aktivität ab. Unter Actions lässt sich der Workflow wieder einschalten.

## Lokal ausführen

Benötigt Python ab 3.12, `osmium-tool` und `tippecanoe`.

```sh
pip install --editable ".[dev]"
pytest
python -m mountain_buddy_data map
python -m mountain_buddy_data terrain
```

Gebiet, Quellen und Mindestmengen stehen in `config/pilot.toml`. Liefert eine Quelle zu wenige Daten oder ist die Testroute nicht berechenbar, bricht der Lauf vor dem Hochladen ab.

## Datenquellen

- © OpenStreetMap-Mitwirkende, [ODbL 1.0](https://www.openstreetmap.org/copyright), über Geofabrik. `map.pmtiles`, `skitours.geojson` und `routing.tar` sind abgeleitete Datenbanken und stehen ebenfalls unter der ODbL.
- Datenquelle: Bayerische Vermessungsverwaltung – [www.geodaten.bayern.de](https://geodaten.bayern.de/opengeodata/), CC BY 4.0. Daten verändert (gemittelt auf 10 m, Neigung und Exposition abgeleitet).
- Copernicus DEM GLO-30, außerhalb Bayerns: © DLR e.V. 2010–2014 und © Airbus Defence and Space GmbH 2014–2018, bereitgestellt unter COPERNICUS durch die Europäische Union und ESA; alle Rechte vorbehalten.
