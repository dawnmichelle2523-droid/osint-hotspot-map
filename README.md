# GeoRiskGlobal OSINT hotspot map

Live OSINT map and intelligence tools, plus the Stage 1 multi-tenant client portal.

## Client portal (Stage 1)

Emerald Solutions is the first tenant. Finished Claude PDFs enter the portal through Dawn’s admin desk or the authenticated publish API. Drafts stay hidden until sign-off.

| Surface | URL |
| --- | --- |
| Emerald portal | `/portal/emerald` or `/emerald` |
| Emerald host | `https://emerald-georisk.com/` (root opens the portal) |
| GeoRiskGlobal host | `https://georiskglobal.com/portal/emerald` |
| Admin | `/portal/admin` or `/admin` |
| Publish API | `POST /api/v1/reports` |

The existing map stays at `/map`. On `georiskglobal.com`, `/` remains the public homepage.

### How Claude reports fit

Claude still drafts on demand from the existing map tools. When a PDF is finished, an assistant or Dawn uploads it with tenant, region, tier, date, title, and three headlines. Use `status: "draft"` when Dawn should review it first. Publishing emails matching subscribers.

### Vercel environment variables

Set these on the Vercel project. Do not commit real values.

| Variable | Purpose |
| --- | --- |
| `SESSION_SECRET` | Signs the portal login cookie. Use a long random string. |
| `PORTAL_API_KEY` | Bearer token for `POST /api/v1/reports` and `POST /api/v1/reports/<id>/publish`. |
| `RESEND_API_KEY` | Resend API key. If unset, emails dry-run and the portal still works. |
| `FROM_EMAIL` | Sender. Defaults to `riskdesk@emerald-georisk.com`. |
| `BLOB_READ_WRITE_TOKEN` | Vercel Blob read-write token. Required for durable storage on Vercel. |
| `PORTAL_STORAGE` | `auto` (default), `local`, or `blob`. |
| `PORTAL_ADMIN_EMAIL` / `PORTAL_ADMIN_PASSWORD` | Bootstrap Dawn’s admin account. |
| `PORTAL_DEMO_EMAIL` / `PORTAL_DEMO_PASSWORD` | Optional demo client account for Emerald. |
| `PUBLIC_BASE_URL` | Origin used in email links, for example `https://emerald-georisk.com`. |
| `PORTAL_EMAIL_ATTACH_PDF` | Set `true` to attach the PDF to subscriber emails. |

Local development uses SQLite under the existing data directory (`./data/portal/portal.db`, or a temp folder on a read-only Vercel bundle). On Vercel production, connect a Blob store to the project and add `BLOB_READ_WRITE_TOKEN` so the SQLite snapshot survives cold starts.

Seed accounts after setting the password variables:

```bash
python -m portal.seed
```

The process also seeds those accounts on startup when the variables are present.

### Local run

```bash
pip install -r requirements.txt
python app.py
```

Then open `/portal/emerald/login` or `/portal/admin/login`.

### Tests

```bash
python -m unittest discover -s tests
```
