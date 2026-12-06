# Connect

The SDK works the same against the Amygda cloud or your own machine; only the setup differs.

| | Amygda cloud | Your own machine |
|---|---|---|
| Where the analysis runs | on Amygda's servers | on your computer or server, in Docker |
| Where your data goes | uploaded to Amygda for the session, deleted when it ends | nowhere: it stays on your machine |
| What you get from Amygda | an **API key** | a **licence file** |
| What you need to install | only this SDK | this SDK and [Docker](https://docs.docker.com/get-docker/) |
| Who creates API keys | Amygda | you, with one command |

## Amygda cloud

Ask Amygda for an API key and set it once in your shell (or your notebook's environment):

```bash
export AIENGINE_API_KEY=<your key>
amygda-ai-engine health      # says "ready" when everything is set up
```

## Your own machine

Ask Amygda for a licence file (for example `my-company.licence`). With Docker running:

```bash
amygda-ai-engine local up --licence my-company.licence --with-web
```

This starts the AI Engine at `http://localhost:8000` and the web app at
`http://localhost:8080`. The first time, create an API key with the two commands it prints:

```bash
docker compose -p amygda-ai-engine exec api amygda-ai-engine-admin orgs create "My team"
docker compose -p amygda-ai-engine exec api amygda-ai-engine-admin keys create --org "My team" --name "my key"
```

The key is shown once; keep it safe. Then:

```bash
export AIENGINE_BASE_URL=http://localhost:8000
export AIENGINE_API_KEY=<the key you just created>
amygda-ai-engine health
```

`amygda-ai-engine local down` stops it and keeps your data for next time.

## In Python

```python
from amygda_ai_engine_sdk import Client

client = Client()  # reads AIENGINE_API_KEY (and AIENGINE_BASE_URL, if set)
client.wait_until_ready()
```

You can also pass them directly: `Client(api_key=..., base_url=...)`. Keep the key out of your
code and notebooks; the environment variable is the safer place.

## Sessions

Everything you upload and run lives in a **session**, a private workspace:

```python
with client.session(name="rail review") as session:
    ...
```

The session and everything in it are deleted when the `with` block ends. Pass `keep=True` to
keep it; `client.sessions()` lists your sessions and `client.get_session(id)` opens one again. A session also ends by itself
after a period without activity.

See [`Client`](../reference/client.md) and [`Session`](../reference/session.md) for every option.
