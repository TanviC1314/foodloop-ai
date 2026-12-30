# Logging and monitoring

## Logs

The API writes one JSON object per line to standard output:

```json
{"time": "2026-12-30T16:02:11.204+00:00", "level": "info", "event": "request",
 "request_id": "9f2c4a1be07d4c55", "method": "GET",
 "route": "/api/v1/donations/{listing_id}", "status": 200, "ms": 14.2, "user_id": 7}
```

```powershell
docker compose logs -f backend
```

- **Request id.** Every response carries `X-Request-ID`. A proxy may supply one (8 to 64
  letters, digits or hyphens). An unforeseen failure answers 500 with the id as a
  "reference", so a user's report can be matched to the log line.
- **What is left out.** Bodies, query strings, the ids in addresses and exception messages,
  any of which can hold names, email addresses or passwords. A failure is logged with its
  type and the file and line of each step. The user is recorded as a number.
- **The other logs.** The API server's own access log is off, since it repeated each request
  with its query string. The web server's log keeps the path (with ids) but not the query
  string. It does record client IP addresses.
- **Level.** `LOG_LEVEL` (default `INFO`). Successful health checks appear only at `DEBUG`.

## System screen

An administrator's **System** screen, and `GET /admin/system`, show since the last start:
requests and server errors, the median and 95th percentile response time of the latest 1,000
requests, which routes have failed, and a database round trip.

## Health

`GET /health` answers `{"status": "ok"}` only if the database responds. Docker Compose uses
it to order start-up.

## Limits

- **Nothing alerts anyone.** Someone has to look.
- The figures are held in memory by one process: they reset on restart, and several
  instances would each count separately.
- Logs are kept only as long as Docker keeps them. There is no rotation, search or
  dashboard configured.
