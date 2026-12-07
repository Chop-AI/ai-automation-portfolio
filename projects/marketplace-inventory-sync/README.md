# Marketplace inventory sync

A local service that reconciles a warehouse CSV with a seller cabinet. It updates only the sizes that changed, refuses to wipe the catalog when the file is missing, and attaches traceability codes to the orders that require them.

This is a cleaned, anonymized port of a production-style FBS sync. Warehouse ids, barcodes, and codes in this folder are synthetic. Demo mode never calls a paid API.

## Before → after

| Before | After |
| --- | --- |
| An operator pasted stock for a catalog of about 3,000 sizes by hand. | One pass reads the CSV and writes only the sizes whose amount changed. |
| A bad export could zero the cabinet, or a duplicate row could publish the wrong amount. | Missing, empty, and invalid files do not write. Conflicting duplicates are rejected with both values. |
| HTTP 429 pauses and partial batch failures were easy to miss. | 429 and 5xx retry up to 5 times. A 400/409 batch is split until the bad size is isolated. 401/403 stops the rest of the pass. |
| Traceability codes were copied into orders one by one. | Orders that require a code take one free code for the same barcode. The shipment is left open. |

## Architecture

```mermaid
flowchart LR
  csv[Warehouse CSV] --> parse[Validate and dedupe]
  parse --> plan[Map barcodes to sizes]
  catalog[Seller catalog] --> plan
  plan --> diff[Diff against current stock]
  diff --> write[Batched conditional writes]
  write --> verify[Read back and compare]
  orders[New FBS orders] --> mark[Open supply and attach code]
  write --> db[(SQLite run history)]
  verify --> db
  mark --> db
  db --> page[Local status page]
```

The HTTP client speaks the public seller-catalog shape: card list, warehouses, FBS stock read/write, supplies, and per-order traceability meta. Base URLs and the token are configuration. If the API returns a warehouse with the expected name and a different id, that id is not used.

## Stack

- Node.js 22.18+ (developed on Node 24) and TypeScript
- `node:http`, `node:sqlite`, `node:test`
- No runtime dependencies

## Edge cases

- UTF-8 BOM, CRLF, and a trailing empty line.
- Columns are `barcode;warehouse;amount`. Warehouses in the sample are `Main` → Main DC `910001` and `North` → North Hub `910002`.
- Empty, fractional, negative, leading-zero, and above-100000 amounts are rejected.
- An exact repeat of a barcode and warehouse collapses. Two different amounts do not write.
- The same barcode on two warehouses is not a conflict. Amounts are summed per size on that warehouse only.
- A size is skipped when any of its barcodes is invalid, conflicting, or present in the catalog but missing from the file.
- Catalog products that are absent from the file are not zeroed.
- Reads go out in batches of 1000. Writes go out in batches of 300, and only when the target differs, including an explicit `0`.
- After a write, the same sizes are read again. A mismatch is stored as an error.
- `DRY_RUN=true` reads and does not write stock or codes.
- `SYNC_NORTH_HUB=false` reads North Hub and does not write it.
- Authorization headers are stored as `***`. Configured secrets are stripped from the HTTP log.
- A code that was already sent is not issued again. If no code matches the barcode, the order stays on the open supply with status `waiting_code`.
- One order failure does not stop the pass. The supply is not moved to delivery.

## Run it

Demo mode, one pass, no token:

```bash
npm install
npm test
npm run demo
```

Status page on `http://127.0.0.1:8787` with a repeating demo pass:

```bash
npm start
```

Live mode, after copying `.env.example` to `.env` and setting `MARKETPLACE_TOKEN` plus the real API origins:

```bash
npm run live
```

`npm run sync:once` runs a single live pass and exits. The page and the mock both bind to `127.0.0.1`.

Sample input lives in `sample-data/stocks.csv` and `sample-data/marking-codes.txt`. The marking file keeps the GS separator (`0x1D`). Both files are synthetic.

SQLite history is written to `data/sync.db`. HTTP exchanges are appended to `logs/http.log`. Neither path is committed.
