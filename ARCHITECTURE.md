# Architecture and trust boundaries

The API owns the official MCP SDK session manager. Streamable HTTP runs statelessly at /mcp. Middleware resolves a hashed bearer credential into request-local identity. Tools accept no user ID. REST and MCP use the same transaction functions. Streamlit holds the token server-side and uses HTTP for all business actions.

## Data and checkout

Argon2 protects passwords. A user has one profile and one cart. Cart items use catalog IDs and quantities. Restaurants and dishes keep their official IDs and JSON attributes, excluding descriptions. Profile address coordinates default to the mean of city restaurant locations. The web basket can combine restaurants. Its ETA is the maximum of each dish’s prep time plus travel from its restaurant at 24 km/h, rounded up. The overlay filters ranked results locally and submits selected IDs in one transaction.

A PostgreSQL user row lock or SQLite immediate transaction serializes mutations. Preview records a random five-minute ID, user, cart, versioned snapshot digest, total and approval policy. Placement checks ownership, expiry, use and digest under that lock. It rechecks profile and session restrictions, hours and spending limits. A conditional update consumes the ID. The unique confirmation reference, order snapshot and cleared cart commit together. A model cannot invent a valid checkout by phrasing an instruction differently.

Direct MCP callers can set budget and high-value flags. They can also call placement after preview or cancel directly. The server cannot verify human consent in a third-party UI. A bearer token grants account access. Genie imposes an additional consent gate.

## Conversation

LangGraph routes requests to the planner or pending approval handler. The OpenRouter planner receives the current and previous user request and a structured intent schema. Its only tool is Intent. The agent chooses an eligible catalog ID using MCP results. Delegated purchases go to preview, while browsing returns a shortlist. Nearest uses great-circle distance to the profile coordinates, which default to the city restaurant centroid. Fastest uses delivery ETA. It has no placement tool and receives no restaurant descriptions or tool results. The local parser also extracts food restrictions. Recognized diet and allergy constraints accumulate in chat session state. The server merges them with the profile. A fresh chat clears conversational restrictions while profile safeguards remain.

“Something nice” lacks a concrete selection and triggers a question. “Spicy veg under ₹300 in 30 minutes” supplies actionable filters. Genie ranks open options by affordability, rating, ETA and price. When nothing matches it asks about an alternative. Changing the request discards pending consent. The final preview accepts complete affirmative replies in English and Hinglish. Other approval steps require a plain yes, confirm or haan. Budget, high value, final placement and cancellation are distinct steps. Chat messages, planner usage and state are persisted. A browser reload starts a fresh chat view. A random per-tab key in sessionStorage unlocks an encrypted token in web_sessions.db for up to 24 hours. The browser key is a credential. The API revalidates the bearer on profile load. Sign-out removes the encrypted record. Keep TWIGGY_SESSION_DB on persistent storage when replacing the web process or container. Closing the tab or disabling sessionStorage can require a new login.

The first chat input and subsequent messages both call the same authenticated SSE route. Browsing stores the shortlist and filters in the user's session. The web client requests structured dish cards and submits the chosen dish ID. The server checks membership in the current shortlist, resolves typed names or ordinal references, and narrows ambiguous names before acting. A selection runs a new MCP search with the constraints and requires the exact dish ID. Alternative suggestions cannot implicitly add an item. “My usual” reads the latest non-cancelled order scoped to the current user and applies the same exact-ID check. Chat never reuses a past confirmation.

Set `GENIE_LOCAL_ONLY=1` to prevent calls to the external planner even when an API key exists. Local checks and the conversation evaluation use this mode.

## Operations

Status is derived from elapsed time at 0%, 10%, 25%, 70% and 100% of ETA. SIM_TIME freezes simulation and confirmation checks for tests. Never set it on a live service. The orders table stores the initial or cancelled status. Read track_order for current status.

Use one API process for the in-memory chat locks and test-token rate limit. At scale, use distributed throttling, per-session transactional locks, token revocation controls, usage quotas, indexed catalog search and a retention policy for test accounts and chat data. Protect provider spend before exposing chat. The UI uses a periodic fragment for status. SSE carries tool summaries as they finish and text chunks after composition.
