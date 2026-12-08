# Work with an AI agent

The SDK comes with a skill that teaches Claude Code, Codex, Cursor, GitHub Copilot, Gemini and
other coding agents to run these analyses for you. You ask in plain words; the agent picks the
analysis, starts from settings suggested for your data, explains any change it makes, reads the
warnings before reporting numbers, and keeps a log of every run with code to reproduce it (in
`aie-work/`).

1. Install the SDK and connect it, as in [Connect](connect.md) (cloud: set `AIENGINE_API_KEY`; own machine:
   `local up`, then `AIENGINE_BASE_URL` and `AIENGINE_API_KEY`; an installation your team
   runs: its address in `AIENGINE_BASE_URL` and `AIENGINE_API_KEY`).
2. In the folder where you will work with the agent, install the skill:

   ```bash
   amygda-ai-engine skill install                  # Claude Code
   amygda-ai-engine skill install --agent codex    # Codex
   amygda-ai-engine skill install --agent cursor   # also: copilot, gemini, agents, other
   amygda-ai-engine skill install --global         # for every project, not just this folder
   ```

3. Start a new agent session in that folder (agents load skills when a session starts) and ask,
   for example:
   - "Check whether `pumps.csv` is good enough to analyse."
   - "When did each pump change behaviour, and did the changes come before the failures in
     `failures.csv`?"
   - "Which sensors trend before a failure, and how long until pump 3 reaches a wear of 5.0?"
   - "Do a full health review of this fleet."

No data to hand yet? Ask the agent to use sample data: it suggests samples that suit what
you want to do (trains, aircraft, airport equipment), and you can ask for the full list or
switch at any time. `amygda-ai-engine samples` lists them too.

The agent uses the `AIENGINE_API_KEY` set in your environment and never writes it down. Set it
in the shell you start the agent from; do not paste the key into the chat.

## For agents setting this up

If a user asks you to set up the Amygda AI Engine SDK:

1. **Python environment.** Use the project's virtual environment if it has one (`.venv`);
   otherwise create it with `python3 -m venv .venv` (Python 3.10 or newer). Run every command
   below with that environment's programs (`.venv/bin/python`, `.venv/bin/amygda-ai-engine`;
   `.venv\Scripts\` on Windows). Install the SDK into it:
   `.venv/bin/python -m pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"`.
2. **Ask where the AI Engine should run**, as a choice that says what each one needs
   (see [Connect](connect.md)):
   - **Amygda cloud**: needs an API key from Amygda; nothing else to install. Data is uploaded
     to a session and deleted when the session ends. The user sets `AIENGINE_API_KEY`.
   - **This machine**: needs Docker, installed and running, and a licence file from Amygda.
     Data never leaves the machine. Check `docker info`; if Docker is missing or stopped, send
     the user to <https://docs.docker.com/get-docker/> and wait. Then run
     `amygda-ai-engine local up --licence <their licence file>`. It prints two commands that
     create the first API key: the user runs them in their own terminal, because the key is
     shown once and must not pass through you. The user sets
     `AIENGINE_BASE_URL=http://localhost:8000` and `AIENGINE_API_KEY`.
   - **An installation their team already runs**: needs its address and an API key from
     whoever runs it. The user sets `AIENGINE_BASE_URL` to that address and
     `AIENGINE_API_KEY`.

   A user with neither a key nor a licence asks Amygda for one: an API key for the cloud, a
   licence file for this machine. Never ask for the key in the chat and never write it to a
   file; the user sets the variables in the shell they start you from.
3. Run `amygda-ai-engine health`. It must say `ready`; otherwise its message says what is
   missing (key, address or licence).
4. Run `amygda-ai-engine skill install` (with `--agent` for your agent) in the user's working
   folder. Then tell the user, in plain words, to close this agent and start it again in the
   same folder, from a shell where the variables are set, so the skill loads. From then on,
   follow the skill.
