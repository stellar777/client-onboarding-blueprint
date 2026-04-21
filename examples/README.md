# Examples

Fake-data payloads you can use to test the pipeline without wiring real form providers, databases, or API keys.

## `sample_tally_webhook.json`

A realistic Tally webhook payload for a fictional agency "Acme Labs". POST this to your local webhook handler to test form capture end-to-end.

```bash
# Start the handler locally
python3 form_capture/webhook_handler.py

# In another terminal, replay the sample
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d @examples/sample_tally_webhook.json
```

## `sample_client_context.json`

The shape of the context dict that `load_client_context()` returns after a client has submitted the form and been upserted. Use this with the orchestrator's `--from-json` flag to dry-run the whole pipeline with no database wired up:

```bash
python3 pipeline/orchestrate.py \
  --client-id test-uuid \
  --dry-run \
  --auto \
  --from-json examples/sample_client_context.json
```

The pipeline walks all 12 steps, logs what it would do, and exits clean. No DB reads, no LLM calls (because of `--dry-run`), no external API calls.

Both examples use the fictional "Acme Labs" — safe to commit and share.
