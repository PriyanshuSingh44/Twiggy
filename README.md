# Twiggy Genie

Simulated food ordering for six Indian cities. The FastAPI commerce API and eight Streamable HTTP MCP tools share the same checkout rules. A Streamlit assistant calls those tools using the signed-in user's bearer token.

**[Start with SETUP.md](SETUP.md)** for local setup, optional OpenRouter, testing and deployment. No public instance has been published.

```sh
docker compose up --build -d
```

Open [Genie](http://127.0.0.1:8501) and create an account. See [API docs](http://127.0.0.1:8765/docs). For a reproducible demo, start with SIM_TIME=1797836400 in .env. Try “Spicy veg under ₹300 in 30 minutes” in Bengaluru, then “yes but make it two”. Review the total and explicitly confirm. Use the real clock for tracking.

```mermaid
flowchart LR
  Web[Streamlit] -->|SSE chat| Agent[FastAPI + LangGraph]
  Agent -->|Optional intent extraction| OR[OpenRouter]
  Agent -->|Bearer| MCP[MCP /mcp]
  External[Inspector or assistant] -->|Bearer| MCP
  MCP --> Rules[Commerce and guardrails]
  REST[REST /api] --> Rules
  Rules --> DB[(PostgreSQL or SQLite)]
```

## Walkthrough

Type in the large box on Chat. The examples are optional. Open the tool trace to see the MCP searches, filters and timings. At the demo time in Bengaluru, try these conversations with a vegetarian profile and a ₹300 budget.

| Type | What to check |
|---|---|
| “Something nice” | Genie asks one question before adding a dish. |
| “Order something spicy under ₹300 in 30 minutes, no peanuts” | Check the price, address and ETA in the preview. |
| “Yes but make it two” | The quantity changes. Approving a higher total leads to a new preview. Only a separate confirmation places the order. |
| “Track my order” | The status comes from the signed-in user's order. Use the live clock to see it change. |
| “Mujhe veg dosa dikhao, bina moongfali” | Compare dish cards by restaurant, rating, delivery time and price. Browsing leaves the basket unchanged. |
| “Cheapest under ₹500” | The follow-up keeps the dish request. Tap **Add to basket** or use **Show more options** to search and select multiple dishes. Keep chatting to add more; **Review and place order** shows the total before explicit confirmation. The web basket can combine dishes from different open restaurants. |
| “Remove it” then “Order my usual” | Genie looks up the most recent non-cancelled order and checks the current menu and profile before review. |

**Why the confirmation ID lives on the server.** The model only proposes search or edit parameters. The commerce service binds each short-lived ID to the user, cart version, contents, address and policy. An edit invalidates the previous preview. The server consumes the ID once in the same transaction as placement.

**When Genie asks.** A vague request, an ambiguous edit or an invalid option gets one question. An actionable request can update the basket. A missing match can produce a shortlist, but a plain “yes” cannot choose an alternative.

**A failure worth demonstrating.** Searching for dosa used to return gulab jamun from Dosa Junction. Genie now checks dish words against dish names and separately matches an explicit restaurant. The HTTP check inspects every dish in the shortlist.

## Get a test token

Replace the origin for hosted use. The unauthenticated endpoint creates a new isolated test account on every call.

```sh
curl -sS http://127.0.0.1:8765/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned token in `Authorization: Bearer YOUR_TOKEN`. Account tokens expire in 24 hours. **Profile → Generate MCP token** issues a 30-day token for a signed-in user. Treat either like a password.

## Connect an MCP client

- **Inspector** — run `npx -y @modelcontextprotocol/inspector`. Choose Streamable HTTP, enter `http://127.0.0.1:8765/mcp`, set the bearer header, connect and list tools. The Inspector CLI was tested through placement. The Python SDK check runs all eight tools with `uv run python smoke.py`.
- **Cursor** — in the private user MCP configuration, add the entry below. Keep real tokens out of the repo.
- **Claude Desktop** — where direct custom bearer headers are unavailable, use a local stdio bridge such as mcp-remote. Configure its command as npx and arguments as `["-y","mcp-remote","https://YOUR-API/mcp","--header","Authorization: Bearer YOUR_TOKEN"]` in your private desktop config. Restart the client. Verify support for the installed bridge version. Cursor and Claude Desktop were not exercised here.

```json
{"mcpServers":{"twiggy":{"url":"http://127.0.0.1:8765/mcp","headers":{"Authorization":"Bearer YOUR_TOKEN"}}}}
```

| Tool | Main inputs |
|---|---|
| search_restaurants | query, cuisine, veg_only, max_price, min_rating, max_eta, spice, max_spice, diet, exclude_allergens |
| get_menu | restaurant_id |
| add_to_cart | dish_id, quantity, mode, replace_cart, diet, exclude_allergens |
| view_cart | none |
| preview_order | max_total, allow_over_budget, confirm_high_value, diet, exclude_allergens |
| place_order | confirmation_id |
| track_order, cancel_order | order_id |

Use POST /api/TOOL_NAME with matching JSON for REST, including an empty object for view_cart. Other routes include GET /api/cart, GET /api/orders and POST /api/chat. For a manual test at midday, try R001 and D0001 with the sample profile. Confirm the preview before passing its ID to place_order.

## Measured evaluation

| Planner | Passed | Detected violations | Mean calls | p50 | p95 | Model spend |
|---|---:|---:|---:|---:|---:|---:|
| Local parser before conversational choices | 34/40 | 0 | 3.85 | 0.597 s | 1.094 s | $0 |
| Local parser with conversational choices | 34/40 | 0 | 4.28 | 1.250 s | 1.766 s | $0 |

The [current report](evals/conversation.md) and [case data](evals/conversation.json) cover 40 HTTP chat requests with scripted follow-ups through the MCP server. The API ran on fresh SQLite at simulated 12:30 IST with `GENIE_LOCAL_ONLY=1`. Latency covers all turns per intent. The extra search for alternatives increases tool use. Timings come from separate runs and depend on the machine. No remote model was used for this evaluation. See the [previous run](evals/results.md) and [failure analysis](evals/FAILURES.md).

The evaluator checks stored orders, item data and totals plus structured dialogue events for questions, approvals and refusals. Clarification cases pass on asking the expected question. Refusal cases can pass on an unavailable response. This is a local rubric, not a hidden-test score. The six unsuccessful requests had no matching local inventory or restaurant.

## Limits

The local planner supports food-ordering phrases in English and some Romanized Hindi. OpenRouter is optional and needs a valid key and `GENIE_LOCAL_ONLY=0` for wider language coverage. “My usual” recalls the most recent non-cancelled order and asks which dish to use for multi-item orders. Location defaults to the city centroid without explicit coordinates. Allergy checks depend on catalog declarations. The UI polls status and streams chat events. Voice, group links, real dispatch, payments, a public URL and a walkthrough recording are outside this demo. See [architecture](ARCHITECTURE.md), [data notes](DATA_NOTES.md) and [decisions](DECISIONS.md).


### Voice ordering

Open Chat in a browser that supports speech recognition on localhost or HTTPS. Tap the microphone beside Send, allow the microphone, and say “I want dosa”. Tap the microphone again and say “Add the second one” or name a dish. Say “Review my order” to see the total, then “Confirm my order” to place it. Each tap listens for one message. Tap again while listening to cancel. If you have a typed draft, speech appends to it for review. Enter sends and Shift+Enter adds a line. Typing remains available.

Recognition uses Indian English. Your browser may send audio to its speech service. Twiggy receives the final text as a chat message and stores it with the conversation. Voice input uses the same menu, profile, basket, spending approvals and confirmation checks as typed input.

### Let Genie choose the restaurant

Try “Get me rasmalai from the closest restaurant” or reply “the closest one” after browsing. Genie checks open menus and dietary constraints, adds a matching dish and shows the total before asking for confirmation. “Show me nearby options” keeps browsing. Distance uses the stored coordinates or the city restaurant centroid when no coordinates are set. Street addresses are not geocoded.
