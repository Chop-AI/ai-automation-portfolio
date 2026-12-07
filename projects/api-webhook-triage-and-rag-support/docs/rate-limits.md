# Rate limits

## HTTP 429 and Retry-After

A 429 means the provider accepted the credential and rejected the pace. Read `Retry-After` or `X-RateLimit-Retry` before the next call. If `X-RateLimit-Remaining` is `0`, wait as well.

1. Stop the tight loop. Do not retry immediately.
2. Wait for the hinted seconds, then add a short cushion.
3. Shrink the batch. Stock and CRM writes should stay under the documented batch size.
4. Log the status and the wait. Do not log the authorization header.

```bash
curl -sS -D - -o /dev/null -X POST "https://api.example.com/v1/imports" -H "Content-Type: application/json" -H "X-Signature: <hex-hmac>" -d "{\"source\":\"demo\",\"status\":429}"
```

## Remaining budget

When the remaining budget header is zero, the next request should wait even if the last status was 200.
