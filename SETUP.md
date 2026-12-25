# Twiggy Genie | Remaining setup

**Start with steps 1–3.** They run the full simulated delivery flow on your computer for free. The official dataset is included. No payment details, hosting account or model key are required for that flow.

## 1. Open the project

1. Extract the ZIP. Open the folder containing `compose.yaml` in VS Code or your terminal.
2. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and launch it. On Linux you can also use Docker Engine with Compose v2.
3. Run `docker compose version`. If the command is missing, restart the terminal after installing Docker.
4. Copy `.env.example` to `.env`. On macOS or Linux run `cp .env.example .env`. In Windows PowerShell run `Copy-Item .env.example .env`. Keep this file private.
5. For a predictable demo, set `SIM_TIME=1797836400` in `.env`. This freezes the simulation at 12:30 PM in India. For live tracking and normal expiry, leave it empty. Time of day affects which restaurants can accept orders.

## 2. Start the services

Run in the project directory.

```sh
docker compose up --build -d
docker compose ps
docker compose logs --tail=30 api
```

Wait for a healthy API. The first build downloads dependencies. The database is PostgreSQL in a local volume. The API migrates and seeds it automatically. Expect 120 restaurants and 3,000 dishes.

- Open [API health](http://127.0.0.1:8765/health) and check for `{"ok":true}`.
- Open [Twiggy Genie](http://127.0.0.1:8501). The [API reference](http://127.0.0.1:8765/docs) lists the routes.
- Run `docker compose down` when finished. The named volume keeps accounts and orders. Start again with `docker compose up -d`. Avoid the volume deletion flag if you need the data.

### Alternative without Docker

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Leave the default SQLite URL in `.env`. From the project root, run the following commands.

```sh
uv python install 3.12
uv sync --locked
uv run alembic upgrade head
uv run python -m backend.app.seed
uv run uvicorn backend.app.main:app --port 8765
```

Keep that terminal running. In another terminal in the same folder run `uv run streamlit run web/streamlit_app.py --server.port 8501`. Open the links above. For later commands, substitute `uv run` for `docker compose exec api`. Stop each service with Ctrl+C.

## 3. Verify the ordering flow

1. Select **Create account**. Use a test email, a password of at least eight characters, Bengaluru, a test street address, veg, peanut allergy and a ₹300 budget. Use fictional personal details for demos.
2. Try “Spicy veg under ₹300 in 30 minutes” at the demo time. Expand the tool trace and add a dish. Use **Show more options** to search and select several dishes from the same restaurant. The basket updates without placing an order.
3. Keep chatting to adjust the basket, then click **Review and place order** to see the total, ETA and address. If the total exceeds the limit, approve the extra spend; that only leads to another review. Click **Confirm** to place the order.
4. Open **Orders**. For live status, clear `SIM_TIME`, set `SIM_SPEED=30`, run `docker compose up -d` and place a fresh order. Orders placed under the frozen clock can appear delivered when the clock changes.
5. Run the automated checks below with the demo clock set, the local parser enabled and the services running.

```sh
docker compose exec api python -m pytest -q
docker compose exec api python smoke.py
docker compose exec api python chat_check.py
docker compose exec api python web_check.py
```

The last three commands create simulated users and orders. The smoke test exercises all eight tools, including rejection of a reused confirmation.

## 4. Enable OpenRouter for broader language support

The example configuration uses `GENIE_LOCAL_ONLY=1` so the planner stays offline even if a key is present. Keep this for local checks and evaluations. Set `GENIE_LOCAL_ONLY=0` and restart the API to allow model calls.

1. Create a key at [OpenRouter](https://openrouter.ai/settings/keys). Set a small spending limit. Keep the key out of the web service, screenshots and Git.
2. Choose a fixed model that supports tools and forced tool choice. See [current models](https://openrouter.ai/models) and the dated snapshot in `evals/models.json`. Check availability and current pricing.
3. Set `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` in `.env`. Optionally set `OPENROUTER_FALLBACK_MODEL`. Leave fallback empty when comparing a single model. With a key enabled, user requests and the previous request can be sent to OpenRouter.
4. Run `docker compose up -d --force-recreate api`. With uv, restart the API process. Try a request and look for planner warnings in the API logs. The local parser takes over on provider failure.
5. Run a small comparison, changing model and report filename between trials. Check the recorded model names and token counts. A local parser result does not validate the remote model. Set a spending cap before enabling public access.

## 5. Run the official evaluation

Use a disposable database. Each run creates up to 40 test accounts. Keep the API and evaluator on the same database. To reproduce the included run, use the demo clock, blank model key, and default simulation speed. On Docker run the following.

```sh
docker compose exec -e REPORT=trial.json -e LIMIT=10 -e THROTTLE=3 api python -m evals.run
docker compose exec -e REPORT=final.json -e THROTTLE=3 api python -m evals.run
docker compose cp api:/app/src/evals/final.json ./evals/final.json
docker compose cp api:/app/src/evals/final.md ./evals/final.md
```

Copy results before recreating the container. Add `-e RESUME=1` before `api` to continue an interrupted run under identical conditions. With uv use `uv run python -m evals.run` and shell environment variables. For a deployed test, set the evaluator's `API_URL` to the deployed API origin and `DATABASE_URL` to that service's database, preferably using a read-only connection. Record the revision and model with any submission. Check failures individually.

## 6. Publish the repository when ready

1. Confirm the contest rules and dataset redistribution terms. The ZIP includes the original data and local evaluation reports. Check them before making them public.
2. Create a **new empty public** GitHub repository after the brief unlock, with no initial README. Use a fresh checkout of the ZIP.
3. Run the commands below after replacing YOUR_ACCOUNT and YOUR_REPO. Inspect the staged list before committing. Do not include secrets, local databases or personal test reports.

```sh
git init -b main
git add .
git status --short
git check-ignore .env
git commit -m "Build Twiggy Genie commerce, MCP and chat"
git remote add origin https://github.com/YOUR_ACCOUNT/YOUR_REPO.git
git push -u origin main
```

4. In GitHub Actions check that **Verify** passes. The local test results do not establish the status of hosted CI.

## 7. Deploy the two services

1. Create a PostgreSQL database, for example on [Neon](https://neon.tech/). Copy the direct PostgreSQL connection string with SSL enabled. Use a separate test database for evaluations.
2. On a Docker host such as Render, connect the GitHub repo and create a Docker web service for the API. Use the root Dockerfile and default command `sh start.sh api`. Set health path `/health`. Use one instance and one worker.
3. In the API service's secret settings, set `DATABASE_URL` to the PostgreSQL string. Leave `MCP_URL` unset so the startup script uses the internal port. Leave `SIM_TIME` unset and use `SIM_SPEED=1`. Set the model variables here only if needed. Add provider spending limits and gateway rate limits for signup, chat and the test endpoint.
4. Once the host assigns a domain, set `ALLOWED_HOSTS` to `127.0.0.1:*,localhost:*,your-api.example.com` using the actual hostname without scheme or path. Set `ALLOWED_ORIGINS` to `http://localhost:*,http://127.0.0.1:*,https://your-api.example.com` plus any trusted browser client origins. Redeploy. Verify HTTPS, streaming and forwarding of the Authorization header. Check the seed counts in logs.
5. Create a second Docker web service from the same repo. Override its command with `sh start.sh web`. Set `API_URL=https://your-api.example.com` without trailing slash or /api. Enable WebSockets and use `/_stcore/health` for its health check. This service needs no database password or model key.
6. Visit the public web address on a computer and phone. Sign up and repeat step 3. For MCP Inspector use the instructions in README with the public API origin. Test a real client, another user's order ID, a double confirmation and an allergy conflict.
7. Add the actual live URLs, latest measured results and your demo recording to README. Submit the new public repo URL, web URL, MCP URL, test token instructions and any required video before the contest deadline.

## Troubleshooting

- **No open matches** — check India time, city, diet and whether the cuisine exists there. Use the demo clock locally.
- **401** — get a fresh bearer token or sign in again. **421 or invalid Host** — check the API domain in ALLOWED_HOSTS. A 403 origin rejection needs the trusted client origin in ALLOWED_ORIGINS.
- **API connection error** — check `docker compose logs api web`, service health, port and URL. Inside Compose the web service calls `http://api:8765`.
- **Certificate errors in Docker** — use your organization's approved CA bundle with the Dockerfile's optional BuildKit secret named `ca`. Keep certificate validation enabled. The uv path is also available.
- **Costs missing** — provider usage may omit cost. Treat null as unknown. Review provider billing directly.
