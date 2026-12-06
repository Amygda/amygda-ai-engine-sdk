# Command line

Installing the SDK also installs the `amygda-ai-engine` command.

```bash
amygda-ai-engine health                   # is the AI Engine ready, and does your key work?
amygda-ai-engine modules                  # the analyses you can run
amygda-ai-engine describe change_detection tune
amygda-ai-engine sessions list
amygda-ai-engine sessions delete --all
```

To run the AI Engine on your own machine (see [Connect](connect.md)):

```bash
amygda-ai-engine local up --licence FILE [--port 8000] [--with-web]
amygda-ai-engine local status
amygda-ai-engine local logs
amygda-ai-engine local down
```

`--with-web` also starts the web app at `http://localhost:8080`.

To set up an AI coding agent, see [Work with an AI agent](agents.md).
