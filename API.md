# HTTP API

The local server listens only on 127.0.0.1. All POST requests use JSON with `Content-Type: application/json`.

| Method | Path | Parameters / body |
|---|---|---|
| GET | /api/dashboard | lot=demo or camera |
| GET | /api/frame | lot=demo or camera; latest JPEG |
| GET | /api/reference | lot=demo or camera; empty JPEG |
| GET | /api/export | lot=demo or camera; event CSV |
| POST | /api/simulate | optional slot ID (demo only) |
| POST | /api/reset-demo | {} |
| POST | /api/calibrate | name, image (base64 or data URL), slots, threshold |
| POST | /api/scan | lot="camera", image (base64 or data URL) |
| POST | /api/reserve | lot, kind, optional slot, optional minutes (1–60) |
| POST | /api/release | lot, slot |

A slot object is `{"id":"S01","x":0.1,"y":0.2,"w":0.1,"h":0.2,"distance":20,"kind":"standard"}`. Coordinates are normalized to image width and height. Types: standard, accessible, ev. Threshold: 0.03–0.80 inclusive. Supported images: JPEG, PNG, WebP, maximum 12 MB and 16 megapixels.

Example:
```bash
curl http://localhost:8000/api/dashboard?lot=demo
curl -X POST http://localhost:8000/api/reserve -H 'Content-Type: application/json' -d '{"lot":"demo","kind":"standard","minutes":10}'
```

Mutation endpoints return the updated dashboard, except reserve which returns slot, code, expiry and dashboard. Validation errors return HTTP 400 with an `error` string. The server does not expose cross-origin API access. This prototype is intentionally limited to local use.
