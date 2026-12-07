# Bad payloads

## Invalid JSON and schema mismatches

A 400 with a body that is not JSON, or JSON that misses a required field, is a payload defect. The signature can still be valid. Store the incident and do not guess the missing field.

1. Validate the raw body before you parse business fields.
2. Return the field name that failed. Do not echo the whole body back to the sender if it might contain a secret.
3. Keep a clipped excerpt in the incident record.
4. Ask the sender to replay the original event after the schema fix.

```bash
curl -sS -X POST "https://api.example.com/v1/events" -H "Content-Type: application/json" -H "X-Signature: <hex-hmac>" -d "{\"source\":\"demo\",\"status\":400}"
```

## Duplicate keys

If two rows in one batch disagree, reject the batch instead of keeping the last value.
