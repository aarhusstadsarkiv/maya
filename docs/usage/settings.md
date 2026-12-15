---
title: Settings
---

Maya indeholder en lang række settings, som man kan overskrive efter behov.

En setting findes i enten `settings.yml`, `facets.yml` eller `language.yml` (oplistet nedenfor), og hvis man vil overskrive en setting, skal man oprette en tilsvarende `yaml`-fil i roden af BASE_DIR. Hvis man eksempelvis vil ændre om Maya gemmer på seneste søgning mens man navigerer rundt på andre sider, sætter man værdien til *false*:

```yaml
# settings.yml
search_keep_results: false
```

## Kontrol af konfiguration

Kør kommandoen fra samme arbejdsmappe og med samme bruger og miljø som webserveren.

```sh
.venv/bin/maya check-config local
```

Kommandoen skriver `Configuration OK` ved succes og returnerer en fejlkode ved fejl.
Den kontrollerer bl.a. `SESSION_SECRET`, `API_KEY`, datatyper, cache, crawlere og
skriveadgang til databasemapper. Den starter ingen server, opretter ingen databaser
og afprøver ikke nøglen mod API'et. Maya kan selv oprette `BASE_DIR/data` ved opstart.
Relative databasestier regnes fra arbejdsmappen.

Maya indlæser standardværdier, derefter `settings` og til sidst `settings_local`
fra `BASE_DIR`. For hvert filnavn har `.yml` forrang for `.py`. En ugyldig fil
stopper indlæsningen. Når `TEST` er sat, tilføjes først `tests/settings_test.py`
og derefter sitets egen `settings_test`.

Indlejrede indstillinger flettes nøgle for nøgle. Hvis du kun angiver
`sqlite3.default` i `settings_local.yml`, bevarer du `sqlite3.orders` og
`sqlite3.cache` fra `settings.yml`. Lister erstattes i deres helhed.

## settings.yml

### Planlagte job

De eksisterende crontab-linjer kan genbruges. Følgende kommandoer bruger hver sin
lås under `BASE_DIR/data/locks/` og logger resultatet i `cron.log`, når
`rotating_file` er aktiveret.

```sh
.venv/bin/maya refresh-order-records local
.venv/bin/maya cron local
.venv/bin/maya update-crawler-ips local
.venv/bin/maya sitemap local
.venv/bin/maya cache-cleanup local
```

Brug samme bruger som i crontab ved manuel kørsel. En ekstra kørsel af samme
kommando på samme site stopper straks med `status=locked`. Det gælder også
`sitemap` med forskellige filtre, da de skriver til samme mappe. Låsefilen
bliver liggende. Operativsystemet frigiver låsen, når processen slutter.

| Exitkode | Betydning |
| --- | --- |
| 0 | Jobbet er gennemført |
| 1 | Jobbet er fejlet helt eller delvist, eller en anden kørsel holder låsen |
| 2 | Ugyldige argumenter |

Eksempel på en afsluttende logbesked

```text
job=refresh-order-records status=completed duration=42.310s failed=0 updated=1245
```

Ved fejl i `cron` fortsætter de uafhængige delopgaver. Tjek loggen før en
manuel genkørsel, da nogle mails allerede kan være sendt.

Sitemaps genereres i `BASE_DIR/data/sitemap/`. Et tomt resultat afbryder
udgivelsen. Maya kontrollerer XML-filerne og publicerer delfilerne før
`/sitemap.xml`. Navnet på hver delfil afhænger af indholdet. Brug altid
`/sitemap.xml` som indgangspunkt. Ældre delfiler fjernes efter udgivelsen.

### Sessionscookie

`cookie.secure` er som standard `true`. Behold denne værdi i produktion.
Hvis du udvikler lokalt over HTTP, kan du sætte `cookie.secure` til `false`
i `settings_local.yml`. Starlette sætter altid `HttpOnly` på sessionscookien.
Den tidligere indstilling `cookie.httponly` ignoreres og kan fjernes.

### Open Graph and record caching

Public record, resource and information pages include Open Graph metadata.
Configure a public fallback image and a short site description for link previews.
Aarhus uses these settings and a separate 30-day anonymous record cache:

```yaml
open_graph_image: /static/assets/front-page/topimagelogo_1920.jpg
open_graph_description: "Gå på opdagelse i AarhusArkivet."
proxy_cache_expire: 2592000
sqlite3:
  default: local/data/database.db
  orders: local/data/orders.db
  cache: local/data/cache.db
```

The first anonymous record lookup after verification creates the cache and
stores the API response. Signed-in visitors bypass the cache. Without
`sqlite3.cache`, existing installations use the default database's cache
table.

Before verification, the record challenge reads only the local cache.
Visitors and link preview tools can read the cached title, short description
and public image URL. Missing, disabled or expired entries use site defaults.
The default image also covers restricted images and temporary URLs.
Changes and removals at the API can take up to the configured lifetime to
appear. Expired entries in the separate cache are cleaned up during writes.
Set `proxy_cache_expire` to `null` to disable record caching.

### Proxy cache management

Run the commands from the site installation directory with the same base
directory as the service. For example, on Aarhus production:

```sh
.venv/bin/maya cache-status local
.venv/bin/maya cache-delete-record 000110308 local
.venv/bin/maya cache-cleanup local
.venv/bin/maya cache-clear local
```

- `cache-status` reports the database path, file size, lifetime and entry
  counts. On a shared database the file size includes other tables.
- `cache-delete-record` removes the exact record key, including leading zeroes.
  The next anonymous page lookup after verification can repopulate it.
- `cache-cleanup` deletes expired records and resources. It can run from cron.
- `cache-clear` asks for confirmation unless you pass `--yes`. It deletes all
  cached records and resources, including disabled groups. Other keys such as
  signed object URLs are preserved. SQLite can reuse freed space.

The optional `cache` section overrides individual legacy settings. For example,
to enable a seven-day cache for anonymous resource lookups as well:

```yaml
cache:
  enabled: true
  database: local/data/cache.db
  records: 2592000
  resources: 604800
```

Lifetimes are seconds. Use `null` to disable a group and `0` for no expiration.
Resource caching defaults to disabled. The database and record lifetime
default to the existing SQLite and `proxy_cache_expire` settings.
`enabled: false` disables reads and writes for both groups. Search results
and relations are always fetched separately. The access log records
`cache=hit` or `cache=miss` for eligible API lookups. The pre-verification
Open Graph lookup is excluded from these counts.

### Search browser challenge

`search_challenge_enabled` defaults to `true`. Before `/search` runs any API
calls, visitors complete an automatic JavaScript proof of work and a minimum
two-second wait, then select **Continue to search**. The button becomes available
only when both checks are complete; there is no automatic redirect. It supports
mouse and keyboard activation. The wait happens in the browser and is checked by the server;
no server worker sleeps. Successful verification sets an HttpOnly, SameSite=Lax
cookie valid for 30 minutes (Secure on HTTPS). Search filters are preserved.
The challenge uses Danish when the browser's preferred language (from
`Accept-Language`, including quality weights) is `da` or a Danish regional
variant such as `da-DK`. All other preferences, or a missing header, use English.
This includes the button, progress messages, and verification-error page, with
no additional translation or API requests.
Both challenges and their verification cookies are bound to the visitor's IP using
a keyed hash, without storing the raw IP in either token. Changing IP requires
a new challenge. Cookies can still be shared by clients using the same public IP.

Serve the site over HTTPS and keep `SESSION_SECRET` persistent and identical
across workers. The challenge expires after five minutes. Visitors need
JavaScript and cookies. `/search/json` returns HTTP 403 with
`search_verification_required` until the browser has completed `/search`.
The same middleware automatically verifies visits to `/records/{id}` before
loading the record. The browser submits the proof immediately, without a
button or minimum wait. The signed record cookie lasts 30 minutes.
A valid search cookie also grants record access on its original IP. A record cookie grants access
only to records, including their JSON and HTML subpaths. These subpaths
return HTTP 403 with `record_verification_required` until verified.
The same enable flag and office IP exemptions apply to both flows.
Other visitors need JavaScript and cookies unless exempted below.
Challenge and verified search and record responses must not be cached by a shared proxy.

IP binding uses the ASGI client address, also shown in Maya's access logs; it
does not read forwarded headers directly. Configure Gunicorn/Uvicorn's
`FORWARDED_ALLOW_IPS` to trust only Caddy's actual connecting address, never
`*` on a publicly reachable server. For Caddy on the same machine, use a
loopback upstream and bind Maya with `--host 127.0.0.1`. If Caddy connects from
another machine/container, set the trusted proxy address explicitly and restrict
direct access to Gunicorn. Confirm access logs contain actual visitor addresses,
not one shared proxy address, before relying on IP binding.

This deters simple crawlers, not determined browser automation. Clearance can
be reused for its lifetime and requests still reach Python. Keep concurrency
limits and upstream traffic protection. No database or additional service is
required. Restart Maya after deploying; no Caddy plugin is needed.

#### Office IP exemptions

`search_challenge_allowed_ips` defaults to an empty list. List individual public
IPv4 or IPv6 addresses to let legacy office clients use `/search` and its
subpaths (including `/search/json`) without JavaScript or a verification cookie:

```yaml
search_challenge_allowed_ips:
  - "192.0.2.10"  # Example only; replace with your office's public IP.
```

Ranges, CIDR notation, and hostnames are not accepted. Everyone sharing a listed
public IP is exempt. The same trusted ASGI client address used for IP binding is
used here; supplied forwarding headers are not read directly. Concurrency
limits, authentication, and authorization still apply. Exempt requests log
`challenge=allowed reason=allowlisted_ip` and do not issue verification cookies.
Keep actual office addresses in untracked local settings. For a deployed site
using a separate `BASE_DIR` such as `local`, add the setting there and
restart Maya; upgrading the package alone does not copy site settings.

#### Trusted record crawlers

`record_challenge_trusted_crawlers` defaults to `[]`. Aarhus enables both providers.

```python
"record_challenge_trusted_crawlers": ["googlebot", "bingbot"],
```

Only GET and HEAD requests to the public record page can qualify. Maya checks
the ASGI client IP against the provider's published ranges and requires a
matching User-Agent. Googlebot and Google-InspectionTool use Google's common
crawler list. Bingbot uses Bing's list. The access log records
`challenge=allowed reason=verified_googlebot` or `reason=verified_bingbot`.
Search and record JSON/HTML subpaths still require normal verification.

Run the following command after deployment and daily from the application
directory, using the same site directory as the service.

```sh
.venv/bin/maya update-crawler-ips local
```

Example crontab entry for Aarhus:

```cron
15 3 * * * cd /var/www/aarhus-client && .venv/bin/maya update-crawler-ips local
```

Each successful download atomically replaces its file under
`local/data/crawlers/`. Workers pick up replacements automatically. A failed
download leaves the previous file available and the command exits nonzero.
Missing or unreadable lists fall back to the browser challenge.

#### Challenge access logging

The existing access log includes `challenge=issued`, `challenge=passed`,
`challenge=failed`, or `challenge=allowed` on requests handled by the challenge.
An optional `reason=` explains issuance or rejection, for example
`missing_cookie`, `expired_cookie`, `invalid_signature`, `ip_mismatch`,
`too_early`, `expired_challenge`, or `invalid_proof`. No additional log entry is
written. Tokens, cookies, proof solutions, and IP fingerprints are not added to
logs; query strings on `/_search-challenge` are omitted as well.

`issued` means only that a challenge page was served. A visitor who never
submits it creates no `failed` event. `passed` means verification succeeded,
not that the visitor is necessarily human. `allowed` means a valid cookie
admitted the request; check its HTTP status and duration for search failures.
`failed` also covers protected JSON requests rejected without a valid cookie;
filter to `POST /_search-challenge` when counting verification failures.
Requests rejected by concurrency limits before reaching the challenge retain
their ordinary 429 access entry with no challenge outcome.

Browsers usually omit expired cookies, which is logged as `missing_cookie`;
`expired_cookie` is reported only when an expired cookie is actually submitted.
Compare outcome counts over time with search latency, API timeouts, and CPU
load. Counts represent requests, not unique people or bots.

To disable the challenge in a site's settings:

```yaml
search_challenge_enabled: false
```

## facets.yml

## language.yml
