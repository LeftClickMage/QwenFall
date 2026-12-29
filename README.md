<h1 align="center">Tantis</h1>

<p align="center"><b>Talk, and your Mac does it.</b></p>

Tantis is a voice assistant for the Mac (said like *Jarvis*). It lives in the menu bar as a small bubble, sees your screen, hears you while you hold the talk keys, and clicks and types for you. It is made to work well with small models that run on your own Mac, and also works with OpenAI, Anthropic, Google Gemini, OpenRouter and others.

It is a modified version of [Freefall](https://github.com/walidboulanouar/freefall) by Walid Boulanouar and its contributors. For Macs only.

## What it can do

Say it the way you would say it to a person. These are examples, not fixed phrases:

| | Say or type |
|---|---|
| **Apps and websites** | "open Spotify", "search Google for the weather in Chicago", "open a website about the new Sony camera" |
| **Browser** | "new tab", "reopen the tab I just closed", "open the tab that is playing a video", "open this page in Zen on the left" |
| **Windows and sound** | "put Notes in the top right corner", "switch to the other window", "volume half" |
| **YouTube** | "play a MrBeast video", "find a video I haven't watched about sourdough", "skip to where he talks about the price", "list the apps in this video", "play it in picture in picture" |
| **Questions** | "how do I make a fire" is answered by the model on your Mac; "what's the weather tomorrow" is looked up for you out of sight; "what is 15% of 80", "how many days until March 3" and "what's the shortcut for bold" come at once |
| **The page or document you have open** | "summarize this page", "does it say anything about parking?", "find the word deposit" |
| **Look up** | "look up penguins" opens the search in your browser, "look up a video by ..." finds the video |
| **Photos** | "show me a photo of a red panda" shows it in the bubble, "another one" the next; "look up a photo of the Eiffel Tower" opens pictures in your browser |
| **Showing you where** | "point out where the render button is", "how do I add a cube in Blender?": it marks the place on the screen, then the next one |
| **Sharing** | "send this video to Nora", "share this with Nora on messages and do not send", "copy the link at this time" |
| **Timers and reminders** | "set a timer for 10 minutes", "remind me at 5 to call Nora", "what's on my calendar tomorrow" |
| **Documents** | "write a report on heat pumps in Word", "make a one-page summary of black holes in Word", "generate a research paper on sleep" |
| **Product lists** | "a list of the Citizen ProMaster watches with photo, name and price, in Word" |
| **Files** | "move the essay from Downloads to my Homework folder", "rename these three PDFs to have December 22 at the end", "put it back", "what's the newest file in Downloads?" |
| **Forms** | "fill out this form: my name is ..., a medium shirt, and don't send it" |
| **Questions on a page** | "do questions 3 to 5, but do not submit" |
| **Job applications** | "apply to this", on most application sites, "apply to this internship with help from Simplify". It asks what it does not know, and before it submits |
| **Anything else** | say what you want: the model looks at the screen and clicks and types, step by step |

Common requests run at once, without a model. The rest takes longer, and how well it goes depends on the model.

### Hidden Lookup

When the model on your Mac is not sure of an answer, or when it changes from day to day, Tantis looks it up in a private page that nobody sees: not signed in, no history, and your browser stays as it is. You can also ask for it by name: "use look up to find how long cold brew rests". A plain "look up ..." opens in your browser instead. It reads a few results and tells you the answer with its sources. The bubble fills with dark purple while it does. Without an internet connection it skips this and answers from the model on your Mac, and says when it could not check something. It asks before each one; to let it look things up by itself, turn off **Ask before using "Hidden Lookup"** in Settings > Safety. Autopilot has the same switch above it. Esc twice stops either.

### Documents

Tantis reads web pages on your topic, writes the document from them, names its sources and saves it in your Documents folder. There are five kinds, each with a look of its own:

| Kind | What you get |
|---|---|
| **Summary** | one page: the short answer, a few figures, the points that matter |
| **Report** | findings, sections and tables, to look things up in |
| **Review** | a verdict, with strengths beside weaknesses |
| **Outline** | a skeleton with I., A., 1. |
| **Research paper** | abstract, numbered sections and references, in plain Times New Roman |

- It goes into the app you name, else into Word, else into Google Docs (signed in, in your browser), else into Notes. [More](docs/REFERENCE.md#files-windows-and-questions)
- To change how a kind looks, change the styles of a document Tantis made and save it in Documents as `Tantis Report Template.docx` (or Summary, Review, Outline, Research Paper). The next ones follow it.
- They are written by `gpt-oss:20b` on your Mac (`ollama pull gpt-oss:20b`, for 24 GB of memory and more). A long one takes several minutes.
- The text is checked against its sources, but mistakes still get through. Read a document before you hand it in.
- Product lists only work with shops that let programs read their pages.

## Install

You need a Mac with macOS 14 or later.

**1. Install it.** Open Terminal, paste this line and press Return. It builds the app in a `Tantis` folder in your home folder, which takes a few minutes. If a window offers Apple's Command Line Tools, click Install.

```bash
curl -fsSL https://raw.githubusercontent.com/LeftClickMage/Tantis/main/scripts/get.sh | sh
```

**2. Give it a model.** Either one:

- **Free, on your Mac:** install [Ollama](https://ollama.com/download), open it, then run `ollama pull qwen3.5:4b`. Settings > Models recommends a set for your Mac's memory.
- **A company's model:** paste your key in Settings > Models.

**3. Allow the permissions.** Click the bubble, then the button next to each warning sign ⚠️: Screen Recording (to see), Accessibility (to click and type), Microphone (to hear you) and Input Monitoring (to notice when you use the mouse or keyboard yourself).

**4. Set up your voice.** Download a speech model in Settings > Voice, or skip this and type.

**5. Try it.** Hold ⌃Space, say "open Safari" and let go.

| Later, to | Do this |
|---|---|
| Open it again | `open ~/Tantis/app/build/Tantis.app` |
| Update | run the install line again |
| Remove it | quit Tantis, then delete the `Tantis` folder |

With git instead: `git clone https://github.com/LeftClickMage/Tantis.git && cd Tantis && make build && make open`

## Using it

- **Talk:** hold ⌃Space in any app, say what you want, let go. Or type in the bubble's menu.
- **Stop:** press Esc twice, or the talk keys.
- **Answers** show up in the bubble at the top right. Click one to copy it.
- **Blue bubble:** Tantis is using the mouse and keyboard, so leave them alone. When it turns clear again they are yours, even if Tantis is still writing.
- **Purple bubble:** Tantis is looking something up. Mouse and keyboard stay yours.
- **Hands-free:** turn on Live and start with "Tantis, ...".

| Mode | What it does |
|---|---|
| Background | works in an app while you use others; your pointer stays put |
| Drive | uses the real mouse and keyboard |
| Guide | explains, points and draws, never acts |
| Dry-run | shows what it would do, clicks nothing |

## Privacy

- With a model in Ollama and a speech model on your Mac, your screen and your voice stay on your Mac.
- With a company's model, your screen, the text of the app you are using, and your voice, unless a speech model on your Mac hears it, go to that company while Tantis works for you. Nothing is sent before you click Allow, and the menu bar shows what goes where.
- It looks at your screen only from the moment you ask for something until 10 seconds after it is done. Private mode shows it one app only.
- A Hidden Lookup sends the words of your question to Google, or to DuckDuckGo when Google does not answer, and opens the pages it reads. A question that holds a password, a phone number or an address is not sent.
- Documents, searches and product lists open web pages, as you would in a browser. A document that goes into Google Docs is in your Google account.
- No telemetry.

The [full tables](docs/REFERENCE.md#what-leaves-your-computer) list who gets what, and when.

## Safety

- It asks before it sends, deletes, pays or enters a password. You can turn that off in Settings > Safety.
- It never reads password fields.
- It never replaces a file, and a delete goes to the Trash. Moves and copies can be undone.
- Esc twice stops everything.

Report vulnerabilities privately; see [SECURITY.md](SECURITY.md).

## More

- [Reference](docs/REFERENCE.md): every feature in detail, the command line, all models, the command grammar, and use from other agents (MCP)
- [Benchmarks](BENCHMARKS.md)
- [Contributing](CONTRIBUTING.md): `make test` runs the Python and Swift tests

## License

MIT, see [LICENSE](LICENSE). Tantis is a modified copy of [Freefall](https://github.com/walidboulanouar/freefall) by its contributors.
