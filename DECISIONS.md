# Design decisions

- Use Python 3.12 and lock dependencies in uv.lock. The maintained MCP 1.x SDK supports FastMCP and the required transport.
- Use SQLite for zero-service development and PostgreSQL for Compose and hosting. Alembic tracks the same schema on both.
- Keep the simulated order lifecycle deterministic. Avoid a background queue for a calculation based only on timestamps.
- Use the dataset's explicit egg type and require both open flag and time window. See DATA_NOTES.md.
- Let the model parse requests, with a deterministic offline planner for reproducibility. Server code renders prices and requests approval so a generated response cannot finalize an order.
- Score unavailable requested purchases as failures. Keep the before and after reports for review.
- Show dish cards with the restaurant, price and ETA. Store the shortlist and filters in the authenticated chat session. Match a tapped catalog ID or a typed dish name against that list, ask about ambiguous variants and recheck the exact ID with MCP. A missing match never authorizes a substitution.
- Use the user's latest non-cancelled order for “my usual”. Repeat a single dish with its original quantity only after rechecking availability. Ask which dish to use for multi-item orders.
- Set `GENIE_LOCAL_ONLY=1` for deterministic local testing. It takes precedence over model credentials, including keys loaded from dotenv.
