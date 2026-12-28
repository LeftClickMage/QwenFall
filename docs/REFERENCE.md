# Reference

The details behind the [README](../README.md): how single features behave, what is sent where, the command line, models, the command grammar and MCP.

- [Files, windows and questions](#files-windows-and-questions)
- [Applications with Simplify](#applications-with-simplify)
- [What leaves your computer](#what-leaves-your-computer)
- [Safety in detail](#safety-in-detail)
- [Command line](#command-line)
- [Use any model](#use-any-model)
- [Command grammar](#command-grammar)
- [Use it from other agents (MCP)](#use-it-from-other-agents-mcp)

## Files, windows and questions

**Files.** Tantis never replaces a file and never deletes one for good: a delete goes to the Trash. It stays in your home folder and on your cards and drives, and moves and copies can be undone. If a name fits several files, it moves none of them.

**Which pages are read.** Shops, forms, support pages and forums with hardly a fact in them are no sources: after two of them Tantis searches again with other words ("... explained"). Only when there is nothing better are they used. When no document comes of it, the bubble says why.

**Where a document goes.** A summary, report, review, outline, research paper or product list goes into the app you name (Word, Pages, TextEdit, Notes, Google Docs). Without one, or when that one is missing, it goes into Word; without Word into Google Docs; without that into Notes. Each is also saved in Documents, except a written document that goes to Notes.

Google Docs counts when you are signed in to Google in the browser that is in front (Zen, Safari and others), or else in the one that opens your links. Tantis opens docs.new, and pastes into that new document with Cmd+V; your clipboard is put back. You can move the mouse meanwhile. When you type or click, it waits for a short pause and tries again, for up to two minutes. It pastes into no other page, and not in Private mode or in a dry run. When it cannot be done, the document goes into Word or Notes, the reply says why, and the file in Documents has it. A product list in Google Docs takes its photos from the shop, and some may be missing; the file in Documents has them, and a note has the words only.

**Windows behind others.** A window that is covered comes to the front first, and then the task goes on in it. Name it by its app or by words of its title, or say "the window behind this one". A task that takes something to another place finds its way back by itself: "go to github.com, find my GitHub URL, and paste it into the internship application". Return is not pressed in an application then, as it could send it. Windows in the Dock and on other desktops are not found this way. An application with Simplify is read from the window on top only.

**Pages and windows.** A page that goes to another browser stays open in the first one, and your clipboard is not touched. For a window, say "window" or the app's name. An app that is not open stays closed unless you say "open". Pinned Safari tabs cannot be moved.

**Picture in picture.** The video plays on in the small window that stays on top. It works in Safari, in Zen, and in browsers built on Chromium, such as Chrome and Helium. The tab with the video has to be the one in front in its window.

**Questions.** It works with lettered choices, radio buttons, tick boxes, drop-down lists and boxes to type in, one question or a whole page. It submits only when you ask for that, and not while an answer is missing.

Questions were tested mostly on made-up pages, so watch the first runs on a real site, and check the answers.

## Applications with Simplify

Simplify fills in the form first. Tantis waits for it, corrects what differs from your answers in Settings > Apply with Simplify, and asks you what neither of them knows: one question at a time at the top right, with the form's choices as buttons. You can also say it: "1. Eastern 2. No", "yes, and Boston" and "skip it" all work. What you tell it is added to those answers for the next time. They are kept on your Mac in a text file, `~/.tantis/my-details.txt`, which you can also edit by hand. It attaches the résumé that fits the job, goes through all the steps, and opens the mail that confirms a new account. It stops before the last button unless "Send the application by itself" is on there. "Are you a person" checks and passwords are yours. It was tried on copies of Greenhouse, Rippling, Workday and Lever forms, so read the first real ones over. Some job sites hide their forms from the Mac's accessibility features; Tantis reads those from the picture, with macOS's own text recognition on your Mac. When a site checks your mail address with a code, it presses "Send Code", takes the code from the new mail in your mailbox, and goes on.

## What leaves your computer

Tantis looks at your screen from the moment you press the talk keys, type in its box or turn on Live, while it works for you, and for 10 seconds after. The rest of the time it takes no pictures. While it looks, it streams your screen to the model you pick, like other screen agents. (Private mode follows its one app the whole time it runs.) Before the first frame goes to a company, a warning sign in Settings > Permissions says: "Tantis sends your screen, your voice and the text of the app you are using to <provider>, while it is running." Nothing is sent until you click Allow. While it is connected, the menu bar shows what goes where: "Screen → OpenAI" while it works for you, "Shared with OpenAI when you ask" while idle, and "OpenRouter (Google model)" when a router passes your request on.

A document that goes into Google Docs is stored in your Google account.

| What | Whole screen (default) | Private mode (one app) |
|---|---|---|
| Screen frames | Every window on the display you are working on, one display at a time | That app's windows only, the rest black |
| Voice | While you hold the talk shortcut (⌃Space by default), or always while Live is on | Same |
| Accessibility text | The app being acted on; never password fields | That app only; never password fields |

| Who gets it | What | How often |
|---|---|---|
| Your model (OpenRouter, OpenAI, Anthropic, Google, DeepSeek) | Newest frame, task, accessibility text, your notes for the app in use | Once per planning turn |
| Live model (Google by default, or OpenAI) | Voice and screen | While Live is on: about 1 frame a second while you talk. Not used when a speech model on this Mac is selected |
| DeepSeek, if it is your model, no OpenAI key is saved and no speech model on this Mac is selected | Push-to-talk audio | Per push to talk |
| OpenAI, if its key is saved | Push-to-talk audio, unless a speech model on this Mac is selected; the action and frame for the safety check | Per push to talk; per click or typed text |

The default is a Qwen model in Ollama, which keeps all of it on your Mac; the companies above are used only if you pick one. Settings > Privacy switches between the whole screen and Private mode.

## Safety in detail

Tantis acts for you and stays out of your way, and you can always stop it:

- **Background by default in the app.** It acts in your apps while your pointer stays put. Dry-run (plans, posts nothing) and Drive (real mouse and keyboard, its own opt-in in Settings) are one click away. The command line stays dry-run unless you pass `--live` and confirm.
- **Asks only before what you cannot undo.** Sending a message or email, deleting, purchases and payments, and entering credentials ask first. Everything else runs without a prompt. Settings > Safety turns confirmations off entirely.
- **Esc twice stops everything.** Press it twice within one second; held keys are released. `--live` refuses to start if it cannot listen for this.
- **Your input wins.** In the CLI and in the app's Drive and Dry-run modes, moving the mouse or typing stops the agent. In Background mode you keep working in other apps while it acts, and Esc twice still stops it. With a gamepad, head pointer or other assistive pointer, set Settings > Safety > Pointer tolerance to Assistive: pointer drift no longer counts as taking over, while a deliberate move, a click or a key still does.
- **Passwords stay out.** Password and secure field values are never read or sent.
- **No telemetry.** Timing logs stay on your machine under `runs/`. Frames go only to the model providers you choose; use a local model if that is not acceptable.
- **MCP stays local.** HTTP binds to `127.0.0.1` and requires a bearer token. Anyone with the token can use the same brain and see screen images. Share it only with trusted clients.

## Command line

The `tantis` command is in `.venv/bin` after the first start. `tantis doctor` lists what is missing and how to fix it.

Dry run on your real screen. It prints the commands and the OS events they would cause, and injects nothing:

```bash
export OPENROUTER_API_KEY=...       # and OPENAI_API_KEY for the decision model
tantis run --dry-run --text "search for Jev in the browser" \
  --provider openrouter:anthropic/claude-haiku-5.5 --decider openai:gpt-6-luna
```

When the dry run looks right, go live. Tantis asks you to confirm first. Press **Esc twice** within one second to stop everything; touching the mouse or keyboard pauses the agent.

```bash
tantis run --live --text "search for Jev in the browser" \
  --provider openrouter:anthropic/claude-haiku-5.5 --decider openai:gpt-6-luna
```

Talk instead of typing:

```bash
tantis run --voice --provider gemini:gemini-3.1-flash-lite           # microphone
tantis run --voice-file hello.wav --provider gemini:gemini-3.1-flash-lite
tantis run --voice-file hola.wav --stt whisper-local --stt-language es   # voice stays on this Mac (below)
tantis replay runs/                                                  # timing table of the last run
```

### Voice that stays on your Mac

`--stt whisper-local` (in the app: Settings > Voice > "Voice stays on this Mac") turns speech into text on a Whisper server on this Mac. Tantis sends the audio only to a literal loopback address (127.0.0.1 or ::1), never follows a redirect, ignores proxy settings for this call and sends no key. Live then runs on this Mac too (see [Live](#live-on-this-mac)); the Live models of Google and OpenAI are refused, because they are sent the microphone. The text of your request still goes to the model you picked. No model is bundled; install the server once (tested with whisper.cpp v1.9.5, commit `d1be6fde11ac6e0407606b4e42fe72d34add8037`):

```bash
whisper-server --host 127.0.0.1 --port 8178 --inference-path /v1/audio/transcriptions -l auto -m <model.bin>
```

Use a multilingual model (not `.en`) for other languages, and `-l auto` (the server's own default is English). Another port: `TANTIS_WHISPER_LOCAL_BASE_URL=http://127.0.0.1:PORT/v1`. `--stt-language` takes an ISO 639-1 code (`es`, `fr`, `de`, `pt-BR`, `ar`, `hi`, `zh`, `ja`, `ko`, `ru` ...).

Per-app notes are instructions the model follows in one app only. They are sent with a request only while that app is the target app or in front, never for other apps, and they never turn confirmations off. Up to 10 apps, 5 notes each; stored in `~/.tantis/app-notes.json`. In the app: Settings > Privacy > Notes for one app, which lists the apps that are running under the names your Mac gives them (so on a French Mac, Mail is Courrier). Set `app_notes = false` in the config to never send them:

```bash
tantis notes add Mail "Sign emails with 'Best, Sam'"
tantis notes                                                         # list them
tantis notes remove Mail                                             # or: tantis notes clear
```

## Use any model

| Provider string | Uses |
|---|---|
| `openai:<model>` | OpenAI Responses API, streamed |
| `openai-realtime:<model>` | OpenAI Realtime over WebSocket |
| `anthropic:<model>` | Anthropic Messages API, streamed |
| `gemini:<model>` | Google Gemini, streamed |
| `gemini-live:<model>` | Gemini Live API (audio and frames in) |
| `gemini-computer-use:<model>` | Gemini Computer Use, actions converted to commands |
| `openrouter:<model id>` | any model on OpenRouter, e.g. `openrouter:anthropic/claude-haiku-5.5` |
| `deepseek:<model>` | DeepSeek Chat Completions, streamed with thinking off, e.g. `deepseek:deepseek-flash` (`deepseek-v4-pro` cannot read images) |
| `ollama:<model>`, `lmstudio:<model>`, `vllm:<model>`, `openai-compatible:<model>` | local or self-hosted servers |
| `chatgpt:` or `chatgpt:<model>` | your ChatGPT plan, no API key: runs the Codex CLI you installed and signed in with (`codex login`), locked down (no shell, apps, web search or MCP servers, read-only, ephemeral) to one tool that returns command lines. In the app: Settings > Models > Use my ChatGPT plan |

Decision models (`--decider`): `openai:gpt-6-luna` (OpenAI Decisions API), `structured:<provider string>` (JSON answers from any provider above), `jev` (TypeSafe), `jev:openrouter:typesafe/jev-1.14` (Jev through OpenRouter's Decisions API, same OpenRouter key as the planner), `nemotron` (NVIDIA Nemotron 3.5 Decision 8B on your own vLLM or SGLang server, no key, text only: frames are not sent, the safety gate keeps its offline check as a floor, a malformed or empty reply asks instead of running, and Live mode's `check` tool and MCP `decide` do not work; `TANTIS_NEMOTRON_BASE_URL`, default `http://127.0.0.1:8000/v1`), `local` (offline heuristics, used when no key is set).

With `run --voice`, Tantis keeps listening if speech-to-text fails or the decision model cannot tell whether you were addressing it. While waiting for the first request, it reports each kind of failure once and points you to `--stt` or `--decider`.

With `run --voice-file`, the decision model checks whether you were addressing Tantis. If the model gives no answer, Tantis skips that utterance and keeps listening. When the file ends without an accepted request, the command exits with code 3 if transcription or a decision failed, or code 1 for silence or background speech alone.

Speech-to-text (`--stt`) for push to talk: `openai:gpt-4o-mini-transcribe` by default, `deepseek:asr`, `gemini:<model>`, or on this computer, with no key (table below). `tantis serve` and the app use `deepseek:asr` by themselves when DeepSeek is the model and no OpenAI key is set.

| Model | Download | Notes |
|---|---|---|
| `parakeet:v3` | 670 MB | recommended, 25 European languages |
| `canary:180m-flash` | 580 MB | English, French, German or Spanish, selected with `stt_language` or your system preference |
| `whisper:small` | 250 MB | 99 languages, weaker on single words |
| `whisper:turbo` | 1.1 GB | 99 languages, slow on Intel Macs |

In the app, download and pick one in Settings > Voice. From the command line: `tantis speech-model install parakeet:v3`, then `tantis serve --stt parakeet:v3`. The speech engine (ONNX Runtime, about 121 MB) is added by the build when its Python is 3.12 or 3.13. Nothing installs Python packages later: Settings > Voice only downloads the model. While a model here is in use, your voice stays on this Mac, with Live too. Files come from Hugging Face, pinned to a revision and checked by SHA-256; a copy already downloaded by Handy is reused. After that, transcription is offline. Parakeet and Canary are by NVIDIA (CC BY 4.0), Whisper by OpenAI; the ONNX files are by istupakov and onnx-community.

To remove a downloaded model, run `tantis speech-model remove <model>`, for example `tantis speech-model remove parakeet:v3`. The command prints `missing` once the model folder is gone.

Keys are read from environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, ...) at call time and never written to disk. Use another variable name with `--key-env anthropic=MY_CLAUDE_KEY`. See [`.env.example`](../.env.example).

#### Live on this Mac

With a speech model on this Mac, the Live switch uses that model and your planner instead of a company's Live model. While the switch is on, Tantis listens without the talk keys: start with "Tantis, ..." or just say the request. Sentences without the name are first shown, as text, to your planner's model, which decides whether they were meant for Tantis; talk that was not is dropped. With the switch off nothing listens, and a task that Live started ends. "Ask before sending, deleting, paying" counts here as everywhere, so keep it on if others can be heard by the microphone.

#### How much of the GPU a local model uses

With a Local model, problems (maths, code) go to a bigger one, `qwen3.8:27b-nvfp4` or else `qwen3.5:9b`, which thinks first and then leaves memory. Get it with `ollama pull qwen3.5:9b`; without it, your own model answers. Turn it off in Settings > Models, or set `solver` in the config file.

A model in Ollama on this Mac is held to half of the GPU while it works for Tantis (Settings > Models, `gpu_limit` in the config file, or `tantis serve --gpu-limit 75`; 100 turns it off). Tantis pauses the model for moments at a time, so the share is an average over a second or two, and a step takes about twice as long as without a limit. macOS only.

#### Pointer lane

Optional: with `TANTIS_POINTER=dexter` and `TANTIS_DEXTER_URL=ws://host:port/ws` pointing at a running Dexter-1 server, the planner can write `point "Click the \"Apply\" button"` and a small pointer model finds the target. The clicks, scrolls and drags it returns go through the same safety gate and modes. It only sees frames of the one app the client targets. On an M1 Pro (MLX) a step takes about 0.95 s; a 4090-class GPU is built for about 0.13 s. `tantis doctor` checks the connection. The instruction text and the app's frames go to that server: for a remote one use `wss://` or an SSH tunnel and set `DEXTER_SERVER_KEY` (server) and `TANTIS_DEXTER_KEY` (Tantis); `ws://` to another host is refused unless `TANTIS_DEXTER_ALLOW_CLEARTEXT=1`.

## Command grammar

```
move X Y            click X Y ["name"] [left|right|middle] [xN]     double X Y ["name"]
drag X1 Y1 X2 Y2    scroll X Y DX DY                        type "text"
press KEY[+KEY]     hold KEY | release KEY                  wait MS
hold mouse [left|right|middle] | release mouse
inspect X Y W H     say "short spoken reply"                done "summary"
task add "..." | task activate ID | task done ID | note "..."
point "Click the \"Apply\" button"   (pointer lane, when configured)
press #N            type #N "text"      focus #N             (accessibility element N)
open "Safari"       open "Downloads"                        (open an app or a folder)
open "https://example.com"   open "mailto:hello@example.com"  (Mac app, web page or mail draft)
point X Y ["label"] | point #N ["label"]                     (Guide mode: show, never act)
circle X Y R        arrow X1 Y1 X2 Y2   highlight X Y W H    clear   (ink on the overlay)
```

**Instant commands.** These requests skip the model: the brain matches them first and sends the lines above through the same safety gate and mode.

| Say or type | Runs |
|---|---|
| scroll up / down [N], scroll down a bit | `scroll` at the pointer (push to talk) or the screen centre |
| next tab, previous tab | `press control+tab`, `press control+shift+tab` |
| zoom in, zoom out | `press cmd+=`, `press cmd+-` |
| press cmd+t, press return | `press ...` |
| click, double click, right click | at the pointer when you release the talk shortcut (⌃Space by default) |
| type exactly this: thanks, see you then | `type "..."` at the cursor: every word after it, as heard |
| type hello, type "see you at 5, ok" | `type "..."` (quote text that reads like a task) |
| open Safari, open the Downloads folder | `open "..."`: Background opens without taking focus, Drive brings it forward, Dry-run only checks the name |
| open example.com, open github.com/trending | The Mac app adds `https://` to a bare domain and opens it in the default browser. Private mode requires the shared browser. |
| open mailto:hello@example.com?subject=Hello%20there | Start a draft in the default mail app. Only `subject` and `body` are supported. Private mode refuses mail drafts. |
| volume 7, volume 70%, volume half, volume full | sets the Mac's volume. Up to 10 is in steps of ten (volume 10 is the loudest), larger numbers and % are percentages. Also small, medium, in between, loud, max, mute, up / down (a bit, a lot, by 20) |
| again, a little more | repeats the last scroll (or half of it) within 15 seconds |

On macOS, `open` can use an app's localized display name even when the Mac uses a different language. After trying filenames and running apps, Tantis checks names and bundle identifiers in the usual Applications folders. A translated name never wins over another app's filename, bundle identifier or Info.plist name. If several installed apps match at the same level, nothing opens: use the exact filename or the bundle identifier. In Private mode, `open` still opens only the shared app, whichever of its names you use.

Coordinates are screenshot pixels; the executor maps them to screen points. When the app limits itself to one target app, each turn also lists that app's accessibility elements as `#N`, and the model can act on an element by its number instead of guessing pixels. The app checks the element again right before acting and refuses if it changed.

For models that use a 0–1000 grid, Guide scales each point of a pen or marker stroke to the screenshot. It clips the bounds of boxes, highlights, ellipses and eraser marks to the frame. If both ends of a line or arrow land on one pixel, Guide rejects it.

## Use it from other agents (MCP)

`tantis mcp` serves MCP over stdio. For HTTP, set `TANTIS_MCP_TOKEN` to a random secret generated with `openssl rand -hex 32`, start `tantis mcp --http 127.0.0.1:8766`, and send `Authorization: Bearer <token>` on every request to `http://127.0.0.1:8766/mcp`. Put your provider keys in the environment the server starts in. If a client cannot find `tantis`, use the full path from `command -v tantis`.

Claude Code:

```bash
claude mcp add tantis -- tantis mcp
```

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.tantis]
command = "tantis"
args = ["mcp"]
```

Cursor (`.cursor/mcp.json`):

```json
{ "mcpServers": { "tantis": { "command": "tantis", "args": ["mcp"] } } }
```

Tools:

| Tool | What it does |
|---|---|
| `tantis_observe` | Latest screen frame plus label, mode and tasks |
| `tantis_run_task` | Start a task (`text`, `mode`, optional `provider` and `decider`); returns a task id |
| `tantis_task_status`, `tantis_tasks` | Follow one task or list them |
| `tantis_act` | Send command lines, validated and passed through the safety gate |
| `tantis_decide` | Ask the decision model typed questions about the current frame |
| `tantis_point` | Hand one mouse step (`Click the "Apply" button`) to the optional pointer lane |
| `tantis_stop` | Stop the planner and cancel pending commands |
| `tantis_set_mode` | Switch between `dry-run`, `background`, `drive` and `guide` while idle |

Run `tantis serve` with the app connected and the MCP server drives the app through the same brain. With no app connected, it captures the screen itself and runs in dry-run only.

The optional pointer lane talks to [Dexter-1 0.8B](https://huggingface.co/SteelmanLabs/Dexter-1-0.8B) by Steelman Labs (Apache 2.0); it is not bundled.
