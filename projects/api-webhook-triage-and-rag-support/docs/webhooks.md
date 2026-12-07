# Webhooks

## Signature mismatches

Reject a webhook whose HMAC does not match, and do not store the body. A mismatch is not an incident to classify; it is an unauthenticated request.

1. Read the raw body before JSON parsing.
2. Compute HMAC-SHA256 with the shared secret and compare it with `X-Signature` using a constant-time check.
3. Reject a missing header and a header of a different length.
4. Only then parse and classify 4xx or 5xx events.

```bash
curl -sS -X POST "http://127.0.0.1:8790/api/webhooks" -H "Content-Type: application/json" -H "X-Signature: <hex-hmac>" -d "{\"source\":\"demo\",\"status\":409,\"message\":\"conflict\"}"
```

## Replay

Store the event id when the sender provides one so a replay does not open a second incident for the same failure.
