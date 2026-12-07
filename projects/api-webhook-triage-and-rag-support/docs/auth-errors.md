# Authentication errors

## HTTP 401 and 403

401 means the credential is missing or rejected. 403 means the credential is known and is not allowed to perform the action. Do not retry either status in a loop.

1. Compare the configured secret with the value in the environment, not with a value pasted into the ticket.
2. Confirm the signature is computed over the raw body bytes.
3. Rotate the credential if it was copied into a log or a chat.
4. Ask the sender to retry only after the new secret is installed on both sides.

```bash
curl -sS -X POST "https://api.example.com/v1/events" -H "Content-Type: application/json" -H "X-Signature: <hex-hmac>" -d "{\"source\":\"demo\",\"status\":401}"
```

## What not to do

A 401 is not a rate limit. Adding retries will lock the account or hide a bad deployment.
