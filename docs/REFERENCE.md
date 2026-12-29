# Reference

The details behind the [README](../README.md): how single features behave, what is sent where, the command line, models, the command grammar and MCP.

- [Files, windows and questions](#files-windows-and-questions)
- [Sharing the page](#sharing-the-page)
- [Applications with Simplify](#applications-with-simplify)
- [What leaves your computer](#what-leaves-your-computer)
- [Safety in detail](#safety-in-detail)
- [Command line](#command-line)
- [Use any model](#use-any-model)
- [Command grammar](#command-grammar)
- [Use it from other agents (MCP)](#use-it-from-other-agents-mcp)

## Files, windows and questions

**Files.** Tantis never replaces a file and never deletes one for good: a delete goes to the Trash. It stays in your home folder and on your cards and drives, and moves and copies can be undone. If a name fits several files, it moves none of them.

**Looking things up.** "Look up penguins" is put on your screen, without a model: a search in your browser, with the search engine that is set there (Zen, Firefox, Safari, Orion, Chrome, Arc, Brave, Edge, Helium), its pictures for "look up a photo of ..." or "find me an image of ...", the site itself for "look up Wikipedia", and "look up a video by ..." goes to YouTube. "Look up penguins and tell me how tall they are" is done in the browser and answered. A Hidden Lookup runs by itself where the model is not sure or the answer changes, and otherwise only when you call it by its name: "use look up to find how long cold brew rests" (also "using lookup, who ...", or just "use look up" for the question before). An engine that you name wins: "look up penguins on Bing", "google penguins". Only the name of the engine is read from the browser's settings; when it is not known, Google is used. A Hidden Lookup searches in pages of the app that you do not see: Google, for the answer that stands above its results, else DuckDuckGo, and two source pages for a how-to. Your browser is not opened, and nothing is typed or clicked. The answer is written by the local model from what those pages say, with the sites named under it; a number, a name or a key that stands on none of them is left out. The same goes for what changes (weather, news, prices, who holds an office, release dates, the newest version) and for what the model is not sure of, such as how a program is worked. Everything else it answers itself. For a fact with one answer (a name, a year, a number) it is asked for the bare answer first, about 0.2 s, and Ollama tells how likely the model held it: below 60%, it was guessing, and the question is looked up at once. A server that does not tell this is asked several times over instead. An explanation ("why ...") is not checked that way. First aid, medicine, fire and gas, electric wiring, chemicals, food that can make ill and storms are never answered from memory but always looked up, and in an emergency the answer begins with the number to call. "Use look up" and "and tomorrow?" mean the question before; "look it up" opens a search for it in your browser. "Find out ..." asks for an answer, so it is answered or looked up out of sight. A question with a password, a phone number, an e-mail or street address or a long number in it is not sent. A robot check or consent page is left alone.

**Photos in the bubble.** "Show me a photo of a seal", "can I see a picture of ...", "find me an image of ...": the photo comes up in the bubble at the top right, and your browser stays as it is. A click on it opens the page it is from; "another one" shows the next; "open it in my browser" opens the search. When no photo is found, the browser opens with its pictures. "Look up", "search for", "on Google" and "in my browser" always go to the browser.

**What is known at once.** The date, the time (also in other cities), days until a date, sums, percentages and units are worked out on your Mac, without a model. Which keys do something ("how do I take a screenshot", "what's the shortcut for bold") comes from a fixed list. In Word, Excel and PowerPoint "how do I make this bold" marks the button instead.

**The page or document you have open.** "Summarize this page", "how much is the deposit?", "does it mention parking?", "find the word deposit". The answer comes from the whole text, also the part below the screen, and from nothing else: when the page does not say it, Tantis says that. It works in browsers and in documents that show their text to other apps, such as TextEdit's. Pages that are pictures are looked at instead.

**Writing where you are.** "Write a haiku about lanterns and type it here" puts the text at the cursor, in the app in front.

**Without the internet.** Nothing is looked up then: the local model answers, also when you said "look up" (no page would open), and the bubble does not turn purple. Under an answer that would have been looked up it says that it is from memory, or that the model is not sure of it. Steps in a program are pointed out from memory too. Weather, news, prices, scores and opening hours are not made up: Tantis says that it needs the internet. First aid, medicine, fire and the like get no answer from memory here either, only the number to call. A report, a research paper or a product list says at once that it needs web pages. Wi-Fi that is off is known at once; Wi-Fi that leads nowhere after 2.5 s.

**Which pages are read.** Shops, forms, support pages and forums with hardly a fact in them are no sources: after two of them Tantis searches again with other words ("... explained"). Only when there is nothing better are they used. When no document comes of it, the bubble says why.

**Questions about files.** "What's in my Downloads folder?", "how many PDFs are on my desktop?", "what's the newest file in Documents?" are answered in the bubble. Several files can be renamed at once: "rename the PDFs in Downloads to Trip 1, 2, 3".

**Where a document goes.** A summary, report, review, outline, research paper or product list goes into the app you name (Word, Pages, TextEdit, Notes, Google Docs). Without one, or when that one is missing, it goes into Word; without Word into Google Docs; without that into Notes. Each is also saved in Documents, except a written document that goes to Notes.

**How long a report is.** Two to four pages, when the web says enough. Another length is kept when you name it: "a two-page report", "in 800 words", "a short report", "a detailed report". Pages about somebody or something else of the same name are left out. When there is too little, the report is short, and Tantis says why. A section that comes out thin is looked up once more: the subject and the section's heading go to DuckDuckGo, in a page that you do not see. It takes about five minutes with the GPU limit at 50%, of which about one is for finding and reading the pages; a higher limit in Settings > Models makes it faster, and a named length longer.

Google Docs counts when you are signed in to Google in the browser that is in front (Zen, Safari and others), or else in the one that opens your links. Tantis opens docs.new, and pastes into that new document with Cmd+V; your clipboard is put back. You can move the mouse meanwhile. When you type or click, it waits for a short pause and tries again, for up to two minutes. It pastes into no other page, and not in Private mode or in a dry run. When it cannot be done, the document goes into Word or Notes, the reply says why, and the file in Documents has it. A product list in Google Docs takes its photos from the shop, and some may be missing; the file in Documents has them, and a note has the words only.

**Windows behind others.** A window that is covered comes to the front first, and then the task goes on in it. Name it by its app or by words of its title, or say "the window behind this one". A task that takes something to another place finds its way back by itself: "go to github.com, find my GitHub URL, and paste it into the internship application". Return is not pressed in an application then, as it could send it. Windows in the Dock and on other desktops are not found this way. An application with Simplify is read from the window on top only.

**Pages and windows.** A page that goes to another browser stays open in the first one, and your clipboard is not touched. For a window, say "window" or the app's name. An app that is not open stays closed unless you say "open". Pinned Safari tabs cannot be moved.

**Showing where something is.** "Can you point out where the render button is?", "where is the Color page in DaVinci Resolve?", "circle the Layout tab". A ring with a name appears on it for a few seconds and one sentence says where it is; nothing is clicked. "How do I add a cube in Blender?" lists the steps and marks the first, then the next one when you have done it. It looks at what the app names, its menus, the words in its window and, in Blender, the shape of its bars. When it does not see the thing it says so. Steps it does not know are looked up on the web, when the app has permission for that.

**Asking about a video.** A question about the YouTube video in front goes to its Ask panel. Afterwards the page and the keyboard are back at the video, so the arrow keys skip in it again. When the video does not tell a price, a weight or a release date, Tantis takes the thing's name from the panel and looks that up out of sight; only what is said of that very thing counts, and when nothing is, it says so. Commands can be joined: "skip to the final result and unmute", "skip two minutes and go full screen".

**Picture in picture.** The video plays on in the small window that stays on top. It works in Safari, in Zen, and in browsers built on Chromium, such as Chrome and Helium. The tab with the video has to be the one in front in its window.

## Sharing the page

"Send this video to Nora", "share this with Nora through messages", "text Mom the link to this page". It needs a browser in front and Autopilot (Drive). The message is sent the way every message is: Tantis searches the person in Messages, sees their conversation open before it types a word, reads the text back from the message field, and asks before Return unless you turned that off. "... and say you have to watch this" puts those words before the link. "... and do not send" writes it into the conversation and leaves it there. A name that speech wrote down wrong is found by its sound: Tantis types the first name, then short beginnings of the surname into the search of Messages and compares the names it lists, by code, without a picture or a model. When two are alike, or the likeness is weak, it asks who you mean, and "yes" or the name goes on with it. What you confirm is remembered in `~/.tantis/heard-names.json`, on your Mac only. A file, a screenshot, "it" right after another task, another app (WhatsApp, Reddit) and words of your own ("text Nora that ...") are not this, and go as before. "Email this to Nora" is written by the model as before; it is given the whole address.

**Questions.** It works with lettered choices, radio buttons, tick boxes, drop-down lists and boxes to type in, one question or a whole page. It submits only when you ask for that, and not while an answer is missing.

Questions were tested mostly on made-up pages, so watch the first runs on a real site, and check the answers.

## Applications with Simplify

Simplify fills in the form first. Tantis waits for it, corrects what differs from your answers in Settings > Apply with Simplify, and asks you what neither of them knows: one question at a time at the top right, with the form's choices as buttons. You can also say it: "1. Eastern 2. No", "yes, and Boston" and "skip it" all work. What you tell it is added to those answers for the next time. They are kept on your Mac in a text file, `~/.tantis/my-details.txt`, which you can also edit by hand. It attaches the résumé that fits the job, goes through all the steps, and opens the mail that confirms a new account. It stops before the last button unless "Send the application by itself" is on there. "Are you a person" checks and passwords are yours. It was tried on copies of Greenhouse, Rippling, Workday and Lever forms, so read the first real ones over. Some job sites hide their forms from the Mac's accessibility features; Tantis reads those from the picture, with macOS's own text recognition on your Mac. When a site checks your mail address with a code, it presses "Send Code", takes the code from the new mail in your mailbox, and goes on. In the mailbox it opens that one message, and looks once under Other, in Junk and in a folder for jobs; it presses nothing in the toolbar. When the mail does not come, it says so and stops: open the mail yourself and say "I've opened the email, go on".

With an application in front, "replace the old resume with my new one" or "upload my current resume instead" takes away the file that is there, attaches yours, and looks whether it is there. The rest of the page stays as it is. When Tantis asks which file is your resume, only a file that exists counts as the answer.

### On other application sites, without Simplify

"Apply to this" on the page of the application. Tantis reads the form by its labels and the kind of each box, not by a list of sites, and fills it in from your saved answers, page after page. It was tried on copies of the common systems (Greenhouse, Lever, Workday, iCIMS, Ashby, Google Forms, Taleo, SmartRecruiters, BambooHR, SuccessFactors, NEOGOV) with made-up answers, so real sites will differ: watch the first runs. What it does not know it asks. Voluntary questions on gender, race, disability and veterans get "prefer not to say" where that is offered and you have not saved an answer. It ticks no consent and signs nothing without your permission, leaves robot checks to you, and stops before the last button as above.

### Other forms

"Fill out this form. My name is ..., my email is ..., a medium shirt, and don't send it." Each thing you say goes into the field that asks for it; the rest stays empty and is named at the end. With "don't send it" Return and Space do not send it either. A list of facts alone ("name is ..., email ...") fills the form in front in the same way.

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
| Google, or DuckDuckGo when Google does not answer, and the sites of the results | The words of the question that is looked up; no screen, no name, no cookies kept | Per Hidden Lookup |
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
| send this video to Nora, share this with Nora through messages, text this link to Jordan, send Nora this article | the address of the page in front (a video without its playlist and tracking) into that conversation in Messages (see [Sharing the page](#sharing-the-page)) |
| copy the link, copy the link of this video, copy the link at this time | that address into the clipboard; "at this time" starts a YouTube video where it is now |
| next chapter, previous chapter, mini player, close the mini player, turn off autoplay | YouTube's own key or switch |
| subscribe, subscribe to this channel, hit subscribe | on YouTube, the channel's own Subscribe button, pressed once and checked. Elsewhere, and for "click on the Subscribe button", as any request |
| go to the address bar, show my history, print this page, reader view | the browser's key (reader view in Safari and in Zen only) |
| take a screenshot, take a screenshot of a region, lock the screen | macOS's own keys |
| next song, previous song, pause the music, resume the music | Music or Spotify, only when one is running and playing (or paused, to resume); else as any request |
| set a timer for 10 minutes, a pasta timer for 8 minutes, how long is left, cancel the timer | a timer in Tantis's own process: it rings with a sound, the bubble and a notification |
| remind me at 5 to call Nora, remind me in 20 minutes to check the oven, remind me to buy milk | a reminder in macOS Reminders (macOS asks your permission the first time). The time is said back |
| what's on my calendar today / tomorrow, what's my next event | reads your calendar, on this Mac only, and changes nothing (macOS asks your permission the first time) |
| turn on dark mode, switch to light mode, toggle dark mode | the Mac's appearance, unless it is so already. Not when a website or an app is named |
| eject my SD card, unmount the USB stick, get my card ready so I can pull it out, eject all drives | the card or drive is ejected by macOS, never by force. One in use stays in, and the app that holds it is named when macOS tells. Of several it asks which. "Clear" or "drop my SD card" ejects nothing: it may mean erasing |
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
