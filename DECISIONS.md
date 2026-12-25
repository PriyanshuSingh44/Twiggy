# Design decisions

- Use Python 3.12 and lock dependencies in uv.lock. The maintained MCP 1.x SDK supports FastMCP and the required transport.
- Use SQLite for zero-service development and PostgreSQL for Compose and hosting. Alembic tracks the same schema on both.
- Keep the simulated order lifecycle deterministic. Avoid a background queue for a calculation based only on timestamps.
- Use the dataset's explicit egg type and require both open flag and time window. See DATA_NOTES.md.
- Let the model parse requests, with a deterministic offline planner for reproducibility. Server code renders prices and requests approval so a generated response cannot finalize an order.
- Score unavailable requested purchases as failures. Keep the before and after reports for review.
- Web selections opt into a mixed restaurant basket. Validate and write each batch atomically. Keep the default single-restaurant rule for existing MCP clients. Show five top dish cards and browse more safe matches in a searchable multi-select dialog; adding dishes updates the basket but never places an order. Review the current total and use the explicit server confirmation flow to place an order. Preserve exact catalog IDs and recheck every addition through the shared commerce service.
- Use the user's latest non-cancelled order for “my usual”. Repeat a single dish with its original quantity only after rechecking availability. Ask which dish to use for multi-item orders.
- Set `GENIE_LOCAL_ONLY=1` for deterministic local testing. It takes precedence over model credentials, including keys loaded from dotenv.
- Match affirmative replies against the full message at final checkout. Typed consent and the Confirm button use the same server-issued preview ID. An explicit order confirmation without a pending preview requests a fresh review.
- Use opt-in browser speech recognition per turn. Send final transcripts only. Voice searches show a shortlist before adding, and selections resolve against the displayed catalog IDs. Keep checkout on the shared confirmation path.
- Use one composer for text and speech. Resume same-tab logins across code reloads and web restarts with a random per-tab Fernet key in sessionStorage and encrypted records in a separate SQLite file. Delete the record on sign-out and enforce the existing 24-hour limit. Keep API credentials out of browser storage. Refresh restores the basket and starts a fresh chat.
- For a single dish offered by several restaurants, show the highest-ranked variant per restaurant and keep all variants searchable. Resolve restaurant replies against the displayed shortlist and recheck the selected catalog ID before adding.
- Report aggregate exclusion reasons for matching dish names at open restaurants. Keep the existing nut policy and only offer eligible dessert alternatives for unavailable desserts.
- Allow the model to delegate restaurant selection through a typed intent. Resolve nearest by geographic distance to the profile coordinates after eligibility filters. Fastest uses ETA. A delegated order goes directly to the normal preview and spending approvals. The model cannot place orders. Bound each OpenRouter attempt to 12 seconds and retain the local parser for outages.
