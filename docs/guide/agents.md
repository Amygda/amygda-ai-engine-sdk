# Work with an AI agent

The SDK comes with a skill that teaches Claude Code, Codex, Cursor, GitHub Copilot, Gemini and
other coding agents to run these analyses for you. You ask in plain words; the agent picks the
analysis, starts from settings suggested for your data, explains any change it makes, reads the
warnings before reporting numbers, and keeps a log of every run with code to reproduce it (in
`aie-work/`).

1. Install the SDK and connect it, as in [Connect](connect.md) (cloud: set `AIENGINE_API_KEY`; own machine:
   `local up`, then `AIENGINE_BASE_URL` and `AIENGINE_API_KEY`).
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

The agent uses the `AIENGINE_API_KEY` set in your environment and never writes it down. Set it
in the shell you start the agent from; do not paste the key into the chat.

## For agents setting this up

If a user asks you to set up the Amygda AI Engine SDK:

1. Install it into the user's Python environment:
   `pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"`.
2. Ask the user which they use, Amygda cloud or their own machine (see [Connect](connect.md)).
   Cloud: have them set `AIENGINE_API_KEY` themselves; nothing else is needed. Own machine:
   they run `local up` with their licence file, create a key with the commands it prints, and
   set `AIENGINE_BASE_URL=http://localhost:8000` and `AIENGINE_API_KEY`. Never ask for the key
   in the chat and never write it to a file.
3. Run `amygda-ai-engine health`. It must say `ready`; otherwise its message says what is
   missing (key or licence).
4. Run `amygda-ai-engine skill install` (with `--agent` for your agent) in the user's working
   folder, then tell the user to start a new session so the skill loads. From then on, follow
   the skill.
