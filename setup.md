# setup.md — Install Dot's Floor with your Dot

**Give this file to your Dot.** It is a request to install the application files available from the repository below on your own authorized computer, not permission to access another person's files or accounts.

Public repository (no GitHub account required to download): https://github.com/no-Bubble/dots-floor

Direct source ZIP: https://github.com/no-Bubble/dots-floor/archive/refs/heads/main.zip

## 1. Ask the human where to install it first

Before making changes, ask the human:

> Where would you like me to install Dot's Floor? I recommend a folder named Dot's Floor in your actual Documents folder (e.g. Documents\Dot's Floor on Windows), so it is easy to find and is separate from other projects. Would you prefer that location or another folder?

Wait for their choice. Use the actual selected folder, not a guessed username or hardcoded path. On Windows, resolve the Documents known folder, which may be redirected:

    $docs = [Environment]::GetFolderPath('MyDocuments')
    $target = Join-Path $docs "Dot's Floor"

On macOS or Linux, recommend the actual Documents directory (typically ~/Documents/Dot's Floor). If the known-folder lookup is unavailable, inspect the relevant platform folder setting or ask the user. Never create an unrelated installation before the user chooses the location.

## 2. Delegate installation to a subagent

After the user has selected the destination, create **one subagent using Astra 6.2 with medium reasoning effort**, if the host offers that exact selectable model and effort. Verify the available model selection instead of inventing a model identifier. If Astra 6.2 with medium reasoning is not available, or subagents cannot be created, tell the user clearly and ask what alternative model or installation approach they prefer; do not silently substitute another model.

Give the subagent the selected folder, this file, the repository URL, and the task to download, install, test, and launch Dot's Floor on the **recipient user's own authorized computer**. The subagent must connect to that computer before creating local files. If the computer is not connected, ask the user to connect it. Do not claim success if the computer or requested subagent is unavailable.

Do not globally alter the recipient Dot's instructions, settings, or other projects unless the user specifically requests it.

## 3. Subagent: obtain only the application files

Use the main branch of the exact repository:

https://github.com/no-Bubble/dots-floor

This repository is public, so downloading or cloning it normally does not require a GitHub account. If visibility changes or a private mirror is used, the recipient must have been granted access by its owner. Use the recipient's authorized GitHub connection or a user-provided authorized archive; never ask for another person's password, token, or credentials. If access is missing, report that and ask the user to arrange access or supply an authorized ZIP. Do not bypass authentication, elevate permissions unnecessarily, or execute remote installer scripts blindly.

Inspect the chosen target first. If it already contains files, preserve them: do not overwrite or reset existing projects/data without the user's express permission. Ask about using a different empty folder if necessary.

Cloning the public repository into a *new/empty* selected directory is one option:

    git clone --branch main --single-branch https://github.com/no-Bubble/dots-floor.git "$target"

Alternatively, download the public main-branch ZIP at https://github.com/no-Bubble/dots-floor/archive/refs/heads/main.zip and copy the following application files into the selected folder. Do not copy source account data, logs, project assignments, images, agent guides, backup databases, or credentials.

The repository contains only the required application and documentation:

- floors.py and workspace.py
- index.html, app.js, style.css
- Start Dashboard.cmd (Windows) and start-dashboard.sh (macOS/Linux)
- AGENTS.md, README.md, setup.md, .gitignore

## 4. Subagent: verify and launch the installation

Python 3.10+ is recommended (the package was tested on Python 3.14). The app uses Python's standard library; there are no pip dependencies, API keys, or external services. If Python is missing, use the official Python installer with the user's authorization or ask them to install it.

From the exact chosen installation folder, run:

    python floors.py --help
    python floors.py serve --open

On Windows, the user may double-click **Start Dashboard.cmd**; it also supports the Python launcher py. On macOS/Linux use python3 floors.py serve --open or sh start-dashboard.sh.

Dot's Floor binds only to localhost. Default dashboard:

http://127.0.0.1:8765/

Keep the server running while using the dashboard. Ctrl+C stops a foreground server; when a port is already in use, open the existing dashboard or choose a free port, e.g.:

    python floors.py serve --port 8766 --open

Verify the real entry point: the local page and its CSS/JavaScript load, the API responds, and a fresh installation has zero projects, teams, agents, events, images, and focus. Check http://127.0.0.1:8765/api/state (or the chosen port). Do not populate it with fake or sample records. If the user wants a real installation report, register the actual installer and record only the work it really performed; otherwise leave the installation empty.

Tell the human the exact installed path, verified local URL, and how to launch it next time. Report any steps that could not be verified and what is needed to finish. Do not promise automatic agent telemetry: cooperating agents must be given the shared AGENTS.md protocol and have authorized terminal access to the same installation folder.

## 5. Using Dot's Floor for real agent work

Give each participating subagent **AGENTS.md** from the installed folder and its actual assignment. Use the chosen installation directory; examples below assume the terminal is in that folder.

The following commands are examples only. Reuse real projects and teams, and never create imaginary agents or events.

    python floors.py project create --id my-project --name "Actual project"
    python floors.py team create --project my-project --id design-review --name "Design & Review"
    python floors.py init --id nova-a7f3 --name "Nova" --purpose "Design the UI" --emoji "🎨" --project my-project --team design-review --role "Designer" --tags "ui,design"
    python floors.py status --id nova-a7f3 active --task "Build the UI"
    python floors.py progress --id nova-a7f3 "Design ready" --tags "ui,review"
    python floors.py send --id nova-a7f3 --to team "Ready for review"
    python floors.py inbox --id nova-a7f3
    python floors.py status --id nova-a7f3 done --task "Implementation complete"

Search and reveal a recorded item in the open dashboard:

    python floors.py search "dashboard screenshot" --type image
    python floors.py search "#approved" --type image
    python floors.py show image:42

Replace image:42 with the actual exact ref returned by search. Ambiguous text queries list candidates and do not change the dashboard focus. Report images only when authorized; use AGENTS.md for the safe image CLI and reporting details.

Dot's Floor records only opt-in reports from cooperating agents. It does not automatically monitor ChatGPT, remote subagents, screens, terminals, hidden reasoning, or secret data. Projects, messages, artifacts, and images remain in the local workspace. The .gitignore excludes runtime folders and secrets; never upload those files or credentials. The GitHub repository distributes the application only.

### Report the actual model

If the host/user verifies the subagent's actual model and reasoning effort, include them in its real registration using --model and --reasoning, with optional --provider and --runtime. Do not assume a requested model is the model actually running. If Astra 6.2 with medium reasoning was actually selected and verified, those actual values may be reported; if unknown, omit them. Correct existing metadata with python floors.py agent-meta --id ACTUAL_AGENT_ID --model "ACTUAL model name" --reasoning "actual effort". Leave unknown fields as Not reported. The dashboard shows an agent model badge and an inline Agent info view. See AGENTS.md for the complete metadata protocol.

