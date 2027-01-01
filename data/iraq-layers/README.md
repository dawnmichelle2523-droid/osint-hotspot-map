# Iraq overlay layers

Standalone GeoJSON for the `/iraq` live map, the Operations Room Iraq view, and PDF brief maps.

| File | Layer |
| --- | --- |
| `01-admin-boundaries.geojson` | COD-AB 18 governorates and 101 districts |
| `02-fcdo-travel-advice.geojson` | FCDO all-travel and all-but-essential polygons |
| `02-fcdo-travel-advice.json` | Maintainable FCDO source notes, as-of date, and digitising rules |
| `03-security-incidents.geojson` | Export schema for current security-incident pins |
| `04-oil-energy.geojson` | Main fields, Baiji refinery, Basra oil terminal, Kirkuk-Ceyhan pipeline |
| `05-kurdistan-disputed-territories.geojson` | Indicative Article 140 areas |

Rebuild with `python3 scripts/build_iraq_layers.py` after installing `shapely` and `pandas`.

## Attribution

- Administrative boundaries - OCHA HDX COD-AB IRQ, Iraq Central Statistics Office, CC BY-IGO. https://data.humdata.org/dataset/cod-ab-irq
- FCDO zones - digitised from https://www.gov.uk/foreign-travel-advice/iraq, Open Government Licence v3.0. As of 22 December 2026, still current at 1 January 2027.
- Oil and energy - Global Energy Monitor GOGET March 2026 and GOIT, CC BY 4.0. NETL GOGI facilities, US public domain.
- Disputed territories - indicative shapes derived from COD-AB districts. Not a legal boundary.

Salah al-Din is the spelling used on these layers. COD-AB ADM1 has 18 governorates. Halabja is a Sulaymaniyah district in COD-AB; the Kurdistan Region recognises it as a governorate, and the overlay notes Duhok, Erbil, Sulaymaniyah and Halabja.
