# Timeouts

## HTTP 408, 504, and client timeouts

A timeout means the work may have been applied on the far side. Retry only when the operation is idempotent, and send the same idempotency key.

1. Record the deadline that elapsed and the upstream host.
2. Check whether a later read shows the write already landed.
3. Retry idempotent reads. Do not blindly retry a payment or a shipment close.
4. Surface 504 as upstream timeout, not as a bad payload.

```bash
curl -sS --max-time 10 -X POST "https://api.example.com/v1/events" -H "Content-Type: application/json" -H "X-Signature: <hex-hmac>" -d "{\"source\":\"demo\",\"status\":504}"
```

## Slow dependencies

If only one dependency is slow, fail that branch and keep accepting unrelated webhooks.
