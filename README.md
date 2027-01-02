# GeoRiskGlobal OSINT hotspot map

Live OSINT map, briefings, and risk-assessment pages, plus the Stage 1 client intelligence portal.

## Run locally

```bash
python3 -m pip install -r requirements.txt
DISABLE_BACKGROUND=1 DISABLE_HISTORICAL_SYNC=1 python3 app.py
```

The map stays at `/` and `/map` on hosts other than the Emerald domain. On `emerald-georisk.com`, `/` is the public coming-soon page. The Emerald portal is at `/portal/emerald`. Public pages use `public_site.py` and `static/coming-soon/`. Staff and client pages stay behind sign-in.

## Client portal (Stage 1)

The first tenant is **Emerald Solutions** (`emerald`), with a dark-emerald `#071A14` theme and the approved Emerald GeoRiskGlobal logos.

| Surface | URL |
| --- | --- |
| Public page | `https://emerald-georisk.com/` |
| Emerald host | `https://emerald-georisk.com/portal/emerald` |
| Path alias | `https://georiskglobal.com/portal/emerald` or `/emerald` |
| Admin | `/portal/admin` or `/admin` |
| Reports dispatch | `/admin/reports` or `/admin/dispatch` |
| Operations centre | `/admin/ops` or `/admin/dashboard` |
| Global view (admin preview) | `/admin/global` or `/admin/ops/global` |
| Client operations room | `/operations` or `/portal/operations` |
| Commercial model | `/operations/commercial` |
| Document library | `/admin/library` |
| Publish API | `POST /api/v1/reports` |
| Private document library | `POST /api/v1/library` and `POST /api/v1/library/uploads` |
| Desk snapshot ingest | `POST /api/v1/ops-snapshot` |
| Records-only sent items and lists | `POST /api/v1/portal-records` and `GET /api/v1/portal-records` |
| Claude connector | `https://emerald-georisk.com/mcp` |

Attach `emerald-georisk.com` to the Vercel project when DNS is ready. Until then, use `/portal/emerald` on the existing host.

### Bootstrap accounts

Passwords are never stored in the repo. Seed hashed accounts from the environment:

```bash
export PORTAL_ADMIN_EMAIL="dawn@example.com"
export PORTAL_ADMIN_PASSWORD="choose-a-long-password"
export PORTAL_DEMO_EMAIL="client@example.com"
export PORTAL_DEMO_PASSWORD="choose-a-client-password"
python3 scripts/portal_seed.py
```

The same variables are read on process start, so a Vercel deploy can create the accounts automatically. After an account exists, `PORTAL_ADMIN_PASSWORD` is not written over a password that was saved later.

### Administrator password reset

The portal sign-in page links to **Forgot or set password**. A request for the administrator login email sends a one-time link to `PORTAL_ADMIN_RECOVERY_EMAIL`. The login email itself stays `PORTAL_ADMIN_EMAIL`. If the recovery address is unset, administrator reset is unavailable. The link is built from `PORTAL_EMERALD_ORIGIN` (default `https://emerald-georisk.com`) and opens `/portal/reset-password`, where the administrator chooses a password of at least 12 characters.

### Syria site

`/syria` is a standalone Syria-only site. It uses the same operations-room snapshot, desk snapshot, and private library as `/operations`. Uploads to `POST /api/v1/ops-room` or `POST /api/v1/ops-snapshot` appear in both places. The Syria site has its own home, briefs, governorate pages, live map, Starlink panel, Compliance tab, and headline ticker. Governorate tiles use the same Operations Room component, ratings, incident window, and counts. Daily, Flash Reports, Weekly, and Monthly lists include Deir ez-Zor documents and group by month, newest month first. Flash Reports list documents of type `flash` by file name and issue time, newest first, with a month selector. Document links stay inside `/syria`. It does not show the country tile grid or other countries.

Emerald staff and Syria clients sign in with the existing operations-room accounts. Unauthenticated visitors are sent to the existing sign-in page and return to `/syria` afterwards. Existing administrator and full viewer accounts can open `/syria` automatically. A viewer linked to a client whose areas do not include Syria cannot open `/syria`.

Give a viewer Syria-only access when creating the account, or afterwards:

```bash
curl -X POST https://emerald-georisk.com/api/v1/viewers \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"syria-viewer@example.com","display_name":"Syria viewer","scope":"syria"}'

curl -X POST https://emerald-georisk.com/api/v1/viewers/VIEWER_ID/scope \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scope":"syria"}'
```

A Syria-only viewer can open `/syria` and Syria documents. The same account is refused on `/operations`, other countries, and `/admin/ops`. Client sections still show only that client's documents.

### Middle East site

`/middle-east` is a standalone Middle East site. It uses the same operations-room snapshot, desk snapshot, and private library as `/operations`. Uploads to `POST /api/v1/ops-room`, `POST /api/v1/ops-snapshot`, or the private library with `region=Middle East` appear in both places. The Middle East site shows the Middle East picture, Daily, Flash Reports, Weekly and Monthly tabs, the Middle East headline ticker, the dark live map of security incidents, and the Strait of Hormuz live map. It does not show a Country Threat and Risk Assessment tab, because risk assessments belong to individual countries. The landing page shows Strait of Hormuz and Arabian Gulf threat levels when that data is available, and otherwise omits the regional rating badge. Briefs are grouped by month, including January 2027, and new documents land in the month of their document date. The default month is the newest month that has documents. Document links stay inside `/middle-east`. It does not show the country tile grid or other countries.

Emerald staff and Middle East clients sign in with the existing operations-room accounts. Unauthenticated visitors are sent to the existing sign-in page and return to `/middle-east` afterwards. Existing administrator and full viewer accounts can open `/middle-east` automatically. A viewer linked to a client whose areas do not include Middle East cannot open `/middle-east`.

Give a viewer Middle East-only access when creating the account, or afterwards:

```bash
curl -X POST https://emerald-georisk.com/api/v1/viewers \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"middle-east-viewer@example.com","display_name":"Middle East viewer","scope":"me"}'

curl -X POST https://emerald-georisk.com/api/v1/viewers/VIEWER_ID/scope \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scope":"me"}'
```

A Middle East-only viewer can open `/middle-east` and Middle East documents. The same account is refused on `/operations`, `/syria`, other countries, and `/admin/ops`. Client sections still show only that client's documents.

### Saudi Arabia site

`/ksa` is a standalone Saudi Arabia site. `/saudi-arabia` redirects to `/ksa`. It uses the same operations-room snapshot, desk snapshot, and private library as `/operations`. The site is laid out by Saudi Arabia's 13 administrative regions, each with its own page. Region tiles reuse the Operations Room governorate tile component. National and regional pages list Daily Brief, Weekly Brief, Monthly Brief and Country Threat and Risk Assessment documents by file name and date, newest first, with a month selector. The country page also has a Flash Reports tab for documents of type `flash`. Existing portal documents appear when they are filed; otherwise the page shows an empty state. The site also shows the dark live map of security incidents, the Saudi Arabia headline ticker, and the Starlink panel. It does not show the country tile grid or other countries.

Emerald staff and Saudi Arabia clients sign in with the existing operations-room accounts. Unauthenticated visitors are sent to the existing sign-in page and return to `/ksa` afterwards. Existing administrator and full viewer accounts can open `/ksa` automatically. A viewer linked to a client whose areas do not include Saudi Arabia cannot open `/ksa`. Access to `/ksa` does not grant Syria, Middle East, Iraq, or any other country's data.

Give a viewer Saudi Arabia-only access when creating the account, or afterwards:

```bash
curl -X POST https://emerald-georisk.com/api/v1/viewers \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"saudi-viewer@example.com","display_name":"Saudi Arabia viewer","scope":"ksa"}'

curl -X POST https://emerald-georisk.com/api/v1/viewers/VIEWER_ID/scope \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scope":"ksa"}'
```

A Saudi Arabia-only viewer can open `/ksa` and Saudi Arabia documents. The same account is refused on `/operations`, `/syria`, `/middle-east`, other countries, and `/admin/ops`. Client sections still show only that client's documents.

### Iraq site

`/iraq` is a standalone Iraq site. `/republic-of-iraq` redirects to `/iraq`. It uses the same operations-room snapshot, desk snapshot, and private library as `/operations`. The site is laid out by governorate. The 18 federal governorates each have a page, and Halabja has its own page because the Kurdistan Region recognises it as a governorate. Kurdistan Region governorates are grouped together on the landing page. Governorate tiles reuse the Operations Room governorate tile component, with detailed boundary outlines. National and governorate pages list Daily Brief, Weekly Brief, Monthly Brief and Country Threat and Risk Assessment documents by file name and date, newest first, with a month selector. The country page also has a Flash Reports tab for documents of type `flash`. Existing portal documents appear when they are filed; otherwise the page shows an empty state. The site also shows the dark live map of security incidents, the Iraq headline ticker, and the Starlink panel. The Iraq map has a Layers control for COD-AB governorates and optional districts, FCDO travel-advice zones, security-incident pins, oil and energy sites, and indicative Article 140 disputed territories. The same overlays appear on the Operations Room Iraq view. Standalone GeoJSON copies sit in `data/iraq-layers/` for PDF brief maps. It does not show the country tile grid or other countries.

Emerald staff and Iraq clients sign in with the existing operations-room accounts. Unauthenticated visitors are sent to the existing sign-in page and return to `/iraq` afterwards. Existing administrator and full viewer accounts can open `/iraq` automatically. A viewer linked to a client whose areas do not include Iraq cannot open `/iraq`. Access to `/iraq` does not grant Syria, Middle East, Saudi Arabia, or any other country's data.

Give a viewer Iraq-only access when creating the account, or afterwards:

```bash
curl -X POST https://emerald-georisk.com/api/v1/viewers \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"iraq-viewer@example.com","display_name":"Iraq viewer","scope":"iraq"}'

curl -X POST https://emerald-georisk.com/api/v1/viewers/VIEWER_ID/scope \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scope":"iraq"}'
```

An Iraq-only viewer can open `/iraq` and Iraq documents. The same account is refused on `/operations`, `/syria`, `/middle-east`, `/ksa`, other countries, and `/admin/ops`. Client sections still show only that client's documents.

### Kenya site

`/kenya` is a standalone Kenya site. `/republic-of-kenya` redirects to `/kenya`. It uses the same operations-room snapshot and library as `/operations`, including the filed Kenya rating. The landing page groups Kenya's 47 counties by the eight former provinces. Each county has its own page. County tiles use detailed boundary outlines from geoBoundaries Kenya ADM1. National and county pages list Daily Brief, Weekly Brief, Monthly Brief and Country Threat and Risk Assessment documents by file name and date, newest first, with a month selector. The country page also has a Flash Reports tab for documents of type `flash`. The site also shows the dark live map of security incidents, the Kenya headline ticker, and the Starlink panel. Access is for Emerald staff and clients authorised for Kenya only. A Kenya-only viewer cannot open another country. The Kenya pages stay behind sign-in and are marked noindex.

### Sudan site

`/sudan` is a standalone Sudan site. `/republic-of-sudan` redirects to `/sudan`. It uses the same operations-room snapshot and library as `/operations`. If Sudan has no filed rating, the page shows Rating pending. The landing page groups Sudan's 18 states by region: Khartoum, Central, Eastern, Northern, Kordofan and Darfur. Each state has its own page. State tiles use detailed boundary outlines from geoBoundaries Sudan ADM1. Abyei is not one of the 18 states and is not drawn. The site keeps states in their administrative boundaries and does not draw control lines. National and state pages list Daily Brief, Weekly Brief, Monthly Brief and Country Threat and Risk Assessment documents by file name and date, newest first, with a month selector. The country page also has a Flash Reports tab for documents of type `flash`. The site also shows the dark live map of security incidents, the Sudan headline ticker, and the Starlink panel. Access is for Emerald staff and clients authorised for Sudan only. A Sudan-only viewer cannot open another country. The Sudan pages stay behind sign-in and are marked noindex.

### Client operations room

`/operations` is the read-only client operations room. A viewer account lands here after sign-in. Dawn can open it too. The room shows the live map, daily picture, report library, weekly risk assessment, journey check and a request panel. It does not send email, publish to the client library, or create subscribers.

The Strait of Hormuz tab is a live security-incident map for the Persian Gulf and Gulf of Oman. Desk pins posted under area `hormuz` and matching live reports from the last 3 months appear there. `GET /portal/api/operations/hormuz` returns that map payload.

When a country is selected, Daily, Flash Reports, Weekly, Monthly and Country Threat and Risk Assessment tabs open that country's matching reports. Flash Reports list type `flash` documents by file name and issue time, with a red alert badge and the headline. Each report opens inline at `/operations/reports/<document_id>`. The Country Threat and Risk Assessment tab also shows the structured weekly assessment when one has been filed.

Uganda is a first-class operations-room country (`uganda`). Until a desk rating is filed, the room shows Uganda at **MEDIUM**. Upload a Uganda Country Threat and Risk Assessment to the private library with `region=Uganda` and `doc_type=risk assessment`. The same document then appears on Uganda's Country Threat and Risk Assessment tab.

The Request assessment tab is a pay-per-assessment checkout preview. Basic trip assessment is £600. Full country or deployment assessment is £1,800–£2,400. Site assessment is from £2,500, or £650/day plus travel. Urgent 24-hour turnaround adds 50% to the desk assessment fee, subject to availability. Existing subscribers receive 10% off custom risk assessments. The preview does not charge a card or send email. All figures are GBP, excluding VAT and travel expenses.

The Commercial model tab, also at `/operations/commercial`, lists the Country, Regional, Global and Enterprise subscription tiers, the same pay-per-assessment rates, add-ons, and public market benchmarks.

Viewer accounts can open the back-end pages at `/admin`, `/admin/ops`, `/admin/reports`, `/admin/dispatch`, `/admin/library` and `/admin/library/<document_id>` in read-only mode, and can read the matching GET APIs. Uploading, sending, editing and deleting remain administrator-only. A viewer still lands on `/operations` after sign-in unless the sign-in request named an `/admin` path.

The report library lists every private-library document by default, including documents filed for a named client. Dawn can hide an individual document from the operations room on `/admin/library`. Hidden documents are refused on listing and file download.

Create a viewer with the portal API key. Creating a viewer does not send email unless `send_email` is true. The response includes a one-time set-password link:

```bash
curl -X POST https://emerald-georisk.com/api/v1/viewers \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"viewer@example.com","display_name":"Operations viewer"}'
```

Disable, enable or reset a viewer with `POST /api/v1/viewers/<id>/disable`, `/enable` or `/reset`. Dawn can do the same from **Viewer accounts** on `/portal/admin`.

The Clients directory, client logos, proposals and RFQs, and the structured operations-room content are stored privately and loaded at runtime through the bearer-token API. The repository does not ship client lists, client logos, proposal details or report text. Until those payloads are loaded, the room shows empty client and proposal areas.

A client section shows that client's tagged documents plus general documents for its areas. Add or edit a client with the same API key. Send a `clients` array to load the directory in one request:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/clients \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name":"Example Client","entity":"Emerald Solutions Group","areas":["Cuba"],"aliases":["Example"]}'
```

Upload a client logo after the client exists:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/clients/example-client/logo \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -F "file=@example-client-logo.png"
```

The private library accepts additional regions such as Cuba, Lebanon, Uganda and Mali & Côte d'Ivoire. Library document types also include `proposal` and `rfq`.

The operations room has a Proposals and RFQs area. Until details are supplied, a section shows the known title and **Documents to follow**. Send a `sections` pack, a `proposals` array, or one section with the API key. A section may contain more than one item, a commercial headline, dated key events, and documents grouped by category. Upload the files to the private library first. A document links when its `document_id` is set, or when its title matches a library document exactly. Spreadsheet files can include a separate PDF view id.

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/proposals \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"sections":[{"id":"example-client","client":"Example Client","title":"Example proposal pack","commercial_headline":"Example commercial headline.","key_dates":[{"date":"4 January 2027","event":"Example submission date"}],"items":[{"id":"example-item","title":"Example item","documents":[{"title":"Example technical proposal","category":"Technical proposal","document_id":"LIBRARY_DOCUMENT_ID"}]}]}]}'
```

Update the structured operations-room content with the same API key:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"mode":"replace","callout":"Example callout","areas":{"syria":{"rating":"HIGH","summary":"Example area picture."}}}'
```

`mode` defaults to `merge`. Send `mode: "replace"` to overwrite the stored room content. Partial updates may include `as_of`, `callout`, `areas`, `assessments`, `schedule`, `alerts`, `reports` or `flash_alerts`. Where a later `/api/v1/ops-snapshot` is newer than the stored room content, the room uses the newer snapshot fields.

Syria governorate ratings change only through an approved assessment revision. Desk snapshots, daily briefs, and ordinary `/api/v1/ops-room` merges can still update incidents, counts and notes, but they cannot raise or lower a governorate rating. File a raise or a lowering with the same API key:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/governorate-ratings \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"governorate":"Aleppo","rating":"HIGH","reference":"ESS-TRA-SYR-001 Rev 3.2","effective_date":"2026-12-31"}'
```

`GET /api/v1/ops-room/governorate-ratings` returns the current approved rating for each governorate, including the assessment reference and date.

The first screen of `/operations` and `/admin/ops` shows a compact executive strip and the country rings. Each tile draws its map silhouette from the vendored boundary files, not from report PDFs, so every area has a map even when no daily brief is filed. Open a country with its ring, or with a deep link such as `/operations#syria` or `/admin/ops#iraq`. Each country view holds the brief subsections, map, journey and site check, flash alerts and reports. Inside a country, the sticky subsection rings keep each item within three taps.

Where the library has no daily brief for an area, the tile shows **Daily brief not yet issued**. If a weekly, monthly, risk assessment or situation report exists, the tile offers that latest report instead. A client home puts the latest daily briefs for that client's areas, plus the client's tagged forecast, in front, each as a one-tap PDF, with the matching country views one tap away.

Operators populate these stored fields; the room does not invent them:

- Area `rating_history`: `[{"rating":"HIGH","previous":"MEDIUM","at":"2026-12-28T08:00:00Z"}]`. A rating change is also recorded automatically.
- Area `daily_counts` or `trend_days`: `[{"label":"28 Dec","value":4}]`. The up, steady or down marker compares the latest stored daily count with the 7-day average.
- Area `journey`: `primary_airport`, `notam_status`, `notam_detail`, `route_risk`, `route_detail`, `hospitals` (`name`, `distance`) and `emergency_contacts` (`label`, `phone`, `hours`).
- Area `sites`: `[{"name":"Example site","client":"example-client","place":"Example district"}]`.
- Area `updated_at`: desk verification time. The live-feed time comes from the last live poll.

Pin a flash alert with the same API key:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/flash-alerts \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"id":"example-flash","title":"Example flash alert","detail":"Example detail","area":"syria","severity":"HIGH","clients":["example-client"],"update":"Example first update"}'
```

Send `"status":"resolved"` to mark it resolved. The update trail is stored with the alert.

Link an existing viewer to a stored client without creating an account or sending email:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-room/viewer-clients \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email":"viewer@example.com","client_slug":"example-client"}'
```

A linked viewer lands on that client's home. Administrator and unlinked operator accounts keep the full portfolio and a client switcher. The mapping is stored in the portal database, not in this repository.

### Operations centre

`/admin/ops` is a private big-screen dashboard for the daily operator. It uses the same admin sign-in as `/admin/reports`. The page reads `GET /portal/api/admin/ops`. Verified desk findings are not invented in this repository: if no snapshot has been ingested, the screen says so. Live OSINT events appear separately and are labelled as unverified reported events.

Post a desk snapshot with the existing portal API key:

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-snapshot \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"mode":"merge","area":"dez","rating":"High","headlines":[{"title":"Example headline","detail":"Example detail","source":"Desk notes"}]}'
```

`mode` defaults to `merge`. Send `mode: "replace"` to overwrite the stored snapshot. Partial updates may include any of `as_of`, `snapshot_label`, `callout`, `desks`, `schedule`, `platform`, `areas`, or `global`. Area ids are `syria`, `dez`, `me`, `iraq`, `sudan`, `mali`, `saudi`, `cuba`, `lebanon`, `uganda` and `hormuz`. Inside an area, send only the fields that changed: `rating`, `rating_note`, `ratings`, `headlines`, `counts`, `trend`, `pins`, `triggers`, `air`. A shorthand form also accepts `"area": "syria"` plus those fields at the top level.

### Global view

`/admin/global` and `/admin/ops/global` are the Emerald GeoRisk global view. They use the same admin sign-in as `/admin/ops` and stay closed to clients and portal subscribers. The page is linked from the operations centre only. Set `EMERALD_GLOBAL_VIEW=0` to hide the page and its API until a later client rollout. The page reads `GET /portal/api/admin/global?tenant=emerald`, which is the same dashboard payload as `GET /portal/api/admin/ops` plus the derived `global` object.

Existing snapshot pushes keep working. The optional `global` object is stored beside the current fields:

- `global.countries`: object keyed by covered country id (`syria`, `iraq`, `saudi`, `iran`, `israel`, `lebanon`, `jordan`, `kuwait`, `bahrain`, `qatar`, `uae`, `oman`, `yemen`, `gaza`, `westbank`, `egypt`, `sudan`, `kenya`, `uganda`, `ethiopia`, `rwanda`, `madagascar`, `nigeria`, `cameroon`, `benin`, `mali`, `senegal`, `cotedivoire`, `ukraine`, `cuba`). Each country may include `rating` (`LOW`, `MEDIUM`, `HIGH`, `EXTREME`), `rating_raised_at`, `movement` (`Normal movement`, `Controlled movement`, `Essential movement only`), `movement_today`, `trend`, `incidents_today`, `killed`, `injured`, `bottom_line`, `brief_title`, `brief_path`, and `changed_today`.
- `global.advisory_changes`: US State Department and UK FCDO level moves, each with `body` (`US` or `UK`), `country`, `previous_level`, `new_level`, `at`, and optional `note`.
- `global.official_alerts`: ministry, military and embassy statements, each with `source`, `kind`, `title`, `detail`, `at`, `verified`, `country`, and optional `source_url`. Unverified items stay separate on the page.
- `global.source_health`: official sources with `source`, `last_checked`, `state`, and optional `detail`.

If a country has no filed Emerald rating, the global view shows **Not rated**. Missing counts and movement advice show as a dash. Sample data in this repository uses neutral fixture text only.

Country names on the global view use local SVG flags from `static/portal/flags/4x3/`. Those national flags come from flag-icons under the MIT licence. Gaza and the West Bank use the Palestinian flag. The Kurdistan Region uses the public-domain Kurdistan flag on Iraq governorate tiles and the Kurdistan Region heading.

```bash
curl -X POST https://emerald-georisk.com/api/v1/ops-snapshot \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"mode":"merge","global":{"countries":{"jordan":{"rating":"MEDIUM","movement":"Controlled movement","trend":"Steady","incidents_today":1,"killed":0,"injured":0,"bottom_line":"Sample bottom line for Jordan."}},"advisory_changes":[{"body":"US","country":"jordan","previous_level":"Level 2","new_level":"Level 3","at":"2027-01-02T08:00:00Z"}],"official_alerts":[{"source":"Example Ministry","kind":"ministry","title":"Sample official statement","verified":false,"at":"2027-01-02T07:30:00Z"}],"source_health":[{"source":"UK FCDO","last_checked":"2027-01-02T08:05:00Z"}]}}'
```

### Records-only sent items and distribution lists

`/admin/reports` and `/admin/ops` can show sends and distribution lists that happened outside the portal. Those rows are display records only. Writing them never sends email, never creates portal subscribers or portal reports, and never feeds a mailing or publishing path. They are stored beside the ops snapshot in the portal database, and an ops-snapshot replace does not delete them.

Write or replace the records with the portal API key:

```bash
curl -X POST https://emerald-georisk.com/api/v1/portal-records \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"tenant":"emerald","sent_items":[{"item":"Syria Daily Brief","document":"Example Brief 1 Jan 2027.pdf","region":"Syria","tier":"Daily Brief","sender":"Example Desk <desk@example.com>","subject":"","note":"Optional note","sends":[{"sent_at":"2027-01-01T06:30:00Z","to":[{"name":"Alex Example","email":"alex@example.com","organisation":"Example Org"}],"cc":[]}]}],"distribution_lists":[{"list":"Syria Daily Brief","status":"Active","rule":"Daily, each recipient in a separate email","sender":"Example Desk <desk@example.com>","bcc":"copy@example.com","to":[{"name":"Alex Example","email":"alex@example.com","organisation":"Example Org"}],"cc":[]}]}'
```

`PUT /api/v1/portal-records` accepts the same body and also replaces the stored records. Optional fields may be empty or omitted. Read the records back with `GET /api/v1/portal-records` and the same bearer token, or while signed in as the portal administrator. Client library routes do not return these records.

### Private document library

`/admin/library` is Dawn's private store for daily, weekly, and monthly briefs, risk assessments, forecasts, and similar PDF or Word files. The page, listing, and files require the signed-in administrator session or `Authorization: Bearer $PORTAL_API_KEY`. Client accounts and anonymous visitors cannot open them. File bytes are stored in the private Vercel Blob store, not in the SQLite snapshot, and the API never returns a public Blob URL. Uploading or opening a library document does not send email, create subscribers, or publish anything to the client library.

Re-uploading the same tenant, title, region, document type, and document date replaces the stored file. Pass `document_key` to choose a stable replacement key instead.

Direct upload, for files of 4 MB or smaller:

```bash
curl -X POST https://emerald-georisk.com/api/v1/library \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -F "title=Example Province Daily Brief" \
  -F "region=Syria" \
  -F "doc_type=daily" \
  -F "document_date=2027-01-02" \
  -F "client=Example Client" \
  -F "note=Optional note" \
  -F "file=@example-province-daily-brief.pdf"
```

`doc_type` is `daily`, `flash`, `weekly`, `monthly`, `risk assessment`, `forecast`, `situation report`, `proposal`, `rfq`, or `other`. Staff can upload a flash report to any country with `doc_type=flash`. `client` and `note` are optional. A JSON body with the same fields and `file_base64` is also accepted for small files.

Vercel Functions reject request bodies over 4.5 MB, so files larger than 4 MB must use the chunked upload. Each chunk is at most 3 MB. The maximum stored file is 32 MB.

```bash
# 1. Start a session. chunk_count is ceil(size_bytes / 3145728).
curl -X POST https://emerald-georisk.com/api/v1/library/uploads \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"title":"Example Province Daily Brief","region":"Syria","doc_type":"daily","document_date":"2027-01-02","filename":"example-province-daily-brief.pdf","size_bytes":SIZE,"chunk_count":CHUNKS}'

# 2. PUT each chunk as raw bytes. Index starts at 0. Every chunk except the last must be exactly 3 MB.
curl -X PUT "https://emerald-georisk.com/api/v1/library/uploads/$UPLOAD_ID/chunks/0" \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @chunk-0.bin

# 3. Assemble and store the document.
curl -X POST "https://emerald-georisk.com/api/v1/library/uploads/$UPLOAD_ID/complete" \
  -H "Authorization: Bearer $PORTAL_API_KEY"
```

List documents with `GET /api/v1/library`. Optional query fields are `q`, `region`, `doc_type`, `from`, `to`, and `date`. Results are newest first. Download with `GET /api/v1/library/<id>/file`. Files larger than 3 MB should be read with `Range` requests of at most 3 MB, because a non-streamed Function response is limited to 4.5 MB. The admin page does that automatically.

On `/admin/library`, **Open** stays in the same tab and loads `/admin/library/<id>`. That viewer fetches the PDF with the admin session, using 3 MB range requests when the file is larger than 3 MB, then draws the pages in the page. It does not open a new window.

### Publish from Claude.ai

Dawn can publish a finished PDF directly from Claude Ultra:

1. Open Claude.ai **Settings → Connectors → Add custom connector**.
2. URL: `https://emerald-georisk.com/mcp`  
   Until that domain is attached, use `https://georiskglobal.com/mcp`.
   If the connector form cannot send a custom header, use `https://emerald-georisk.com/mcp?token=<PORTAL_API_KEY>` or `?api_key=<PORTAL_API_KEY>`.
3. Authentication: request header `Authorization` with value `Bearer <PORTAL_API_KEY>`, or the query token above.
4. After connecting, Claude can call `publish_report`, `list_reports`, and `approve_and_publish_report`.

`publish_report` stores the PDF, creates the report, and if `status` is `published` and `notify_subscribers` is true, sends the Resend alert from a report-specific display name at `FROM_EMAIL` (default mailbox `riskdesk@emerald-georisk.com`: Syria briefs use `Emerald Solutions Syria Risk Desk`, Middle East briefs use `Emerald Solutions Middle East Risk Desk`, and other reports use `Emerald Solutions Risk Desk`; an optional `fromName` overrides the display name) with `bcc` and `reply_to` locked to `BCC_EMAIL` / `REPLY_TO_EMAIL` (Emerald default `dmillyard@emerald-solutions.com`). Optional briefing fields `risk_rating`, `rating_badges`, `window_label`, `kpis`, `movement`, `watch_72h`, `access`, `quick_context`, `summary`, `cover_image_base64`, and `cover_image_mime` are stored when provided and omitted from the email when absent. When a JPEG or PNG cover is supplied, or Page 1 can be rendered from the PDF, the alert embeds that cover as an inline CID image with a Quick Context box. If no cover is available, the email keeps the existing text-only risk, key points, and movement layout. Each send is written to the Admin delivery log, including the recipient name, per-recipient status, and Resend message ID. Dawn can review every report and delivery on `/admin/reports`. Drafts stay hidden until Dawn clicks Publish in Admin or Claude calls `approve_and_publish_report`.

The same workflow is available without Claude:

```bash
curl -X POST https://georiskglobal.com/api/v1/reports \
  -H "Authorization: Bearer $PORTAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"tenant":"emerald","region":"Syria","tier":"Daily Brief","report_date":"2026-12-26","title":"Syria daily","headlines":["One","Two","Three"],"pdf_base64":"...","status":"draft","notify_subscribers":false}'
```

### Vercel environment variables

| Variable | Purpose |
| --- | --- |
| `SESSION_SECRET` | Signs portal login cookies. Use a long random value. |
| `PORTAL_API_KEY` | Bearer token for `POST /api/v1/reports` and `/mcp`. |
| `PORTAL_ADMIN_EMAIL` / `PORTAL_ADMIN_PASSWORD` | Dawn's admin account. The password seeds the account only when it does not already exist. |
| `PORTAL_ADMIN_RECOVERY_EMAIL` | Separate recovery mailbox for the administrator password link. Leave unset to disable administrator reset. Do not reuse a public address in this repository. |
| `PORTAL_DEMO_EMAIL` / `PORTAL_DEMO_PASSWORD` | Optional first client account. |
| `RESEND_API_KEY` | Sends subscriber alerts. If unset, delivery is logged as a dry run. |
| `FROM_EMAIL` | Mailbox for subscriber alerts. Defaults to `riskdesk@emerald-georisk.com`. Syria briefs send as `Emerald Solutions Syria Risk Desk`, Middle East briefs as `Emerald Solutions Middle East Risk Desk`, and other reports as `Emerald Solutions Risk Desk`. Pass `fromName` to override the display name. |
| `BCC_EMAIL` | Locked BCC on every client report email. Emerald defaults to `dmillyard@emerald-solutions.com`. |
| `REPLY_TO_EMAIL` | Locked Reply-To on every client report email. Emerald defaults to `dmillyard@emerald-solutions.com`. |
| `BLOB_READ_WRITE_TOKEN` | Private Vercel Blob token. Required in production so PDFs and the portal database survive serverless cold starts. |
| `BLOB_STORE_ID` | Optional Blob store id. Used for private downloads when the token is not present in process env parsing. |
| `PORTAL_STORAGE` | `local` (default without Blob) or `blob`. |
| `PORTAL_BLOB_ACCESS` | Must match the store. Private stores need `private`. |
| `PORTAL_BLOB_SNAPSHOT_PATH` | Object path for the SQLite snapshot. Default `portal/portal.db`. Set a distinct path on each Vercel project that shares the same Blob store. PDFs, covers, and dispatch records are stored beside that snapshot. |
| `PORTAL_EMAIL_ATTACH_PDF` | Defaults to attaching the PDF. Set `false` to omit the attachment. |
| `PUBLIC_BASE_URL` | Fallback origin for portal links in email. |
| `PORTAL_EMERALD_ORIGIN` | Optional Emerald origin override, default `https://emerald-georisk.com`. Password-reset links use this origin and ignore the request Host header. |

Local development and tests use SQLite under the existing writable data directory. On Vercel the filesystem is ephemeral, so create a private Blob store, connect it to this project, and set `BLOB_READ_WRITE_TOKEN`. Uploads go to `https://vercel.com/api/blob` and private reads use the store host with `cache=0`. If `emerald-georisk-portal` and `osint-hotspot-map` share `emerald-portal-blob`, set `PORTAL_BLOB_SNAPSHOT_PATH` to a different value on each project, for example `portal/emerald-georisk-portal/portal.db` and `portal/osint-hotspot-map/portal.db`.

### Tests

```bash
python3 -m unittest tests.test_portal tests.test_portal_mcp tests.test_portal_password_reset tests.test_portal_blob_store tests.test_portal_records tests.test_portal_library
python3 -m unittest discover -s tests -q
```
