# Dot's Floor

A minimal local dashboard for actual cooperating AI agents: projects, teams, roles, status, working timers, activity, messages, images, tags, search, and exact item reveal.

## Install

Send **[setup.md](setup.md)** to your Dot. It asks for your installation location first, then delegates the installation to an Astra 6.2 / medium-reasoning subagent if that exact option is available.

Or clone/download this public repository into a new folder on your own computer. No GitHub account is required to download it. Python 3.10+ recommended (tested on Windows with Python 3.14). No pip dependencies or API keys.

- Windows: double-click **Start Dashboard.cmd**, or run python floors.py serve --open.
- macOS/Linux: run python3 floors.py serve --open or sh start-dashboard.sh.
- Open **http://127.0.0.1:8765/** while the server is running. Ctrl+C stops a foreground server.

Use AGENTS.md for the complete reporting protocol, team commands, tags, search and reveal. Every real participating agent runs the CLI on the same authorized computer. Search records and use show with the exact returned ID to pull them into the open dashboard.

## Privacy and storage

A fresh install has no project data, agents, activity, images, or focus. Local data is created under data/, and individual agent guides under agents/. Actual project files may live in a user-selected projects folder. These folders, runtime records, backups and secrets are excluded from Git. No private prompts, credentials, or personal files are necessary.

The server listens on localhost only. A cooperating agent must have local terminal access and report its own truthful task summaries; this is not automatic screen or agent monitoring. The GitHub repository contains only the application, launchers, and essential instructions.
