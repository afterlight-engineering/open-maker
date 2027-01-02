# Which AI you can use

Open Maker works with an AI you already have. You choose it right where you type, and your messages go straight from your computer to that AI. The rules and prices of the company behind it apply.

| | How it works | Have we tried it? |
| --- | --- | --- |
| **Claude Code** | Open Maker starts the Claude Code you've installed and signed in to. It never sees your sign-in. A sign-in from your Claude Code settings, such as a company gateway, works too | Yes |
| **Codex** | The same | Yes |
| **Cursor, OpenCode** | Open Maker starts them through the [Agent Client Protocol](https://agentclientprotocol.com) | Yes |
| **Copilot CLI, Qwen Code** | The same. They only get Open Maker's tools and none of their own | Not with a real design yet |
| **Gemini CLI** | It isn't in the list yet | When we tried, it told us that Google no longer supports it for personal accounts |
| **Another agent (ACP)** | Any other one that speaks the Agent Client Protocol. You give Open Maker the command that starts it | |
| **Local model** | Ollama and LM Studio work with the OpenAI-compatible API below, with a context length of 64,000 tokens or more. Or set the model up in OpenCode and choose OpenCode here. Small models often can't manage it | Not yet |
| **Anthropic API** | Open Maker sends your messages to Claude with your own API key, and Anthropic bills you. When Claude searches the web for a design, that is one US cent more for each search, and what it finds counts as text that it reads | Yes, the test cube and a change of colours. Not a whole new design yet |
| **OpenAI-compatible API** | For OpenRouter, Ollama, LM Studio and others, but not for OpenAI itself. You write the base URL and, where it needs one, the API key. The model has to be able to use tools. One that can see pictures also looks at what it drew. Open Maker gives it no way to search the web, and doesn't ask it about print settings yet | Not yet |
| **Afterlight Studio's AI, with credits** | We're planning this for people who don't have an AI of their own | |

**What do I write for an OpenAI-compatible API?** Its base URL. For [OpenRouter](https://openrouter.ai/docs/quickstart) that's `https://openrouter.ai/api/v1`, and it needs an API key. On your own computer it's usually `http://127.0.0.1:11434/v1` for [Ollama](https://docs.ollama.com/api/openai-compatibility) and `http://127.0.0.1:1234/v1` for [LM Studio](https://lmstudio.ai/docs/developer/openai-compat). Those two need no API key, unless you [asked LM Studio for that](https://lmstudio.ai/docs/developer/core/authentication). Open Maker asks nobody before you wrote a base URL, or named one in the Terminal as `OPENAI_BASE_URL`.

**Why a context length of 64,000 tokens?** That is how much a model can keep in mind, and Ollama recommends as much for work like this. What Open Maker tells an AI before your first word is about 10,000 tokens already. With less than 24 GB of memory on the graphics card, [Ollama takes only 4,000](https://docs.ollama.com/context-length) until you change it.

**Why not OpenAI itself?** To use tools, its current models need OpenAI's newer [Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses), and Open Maker doesn't support that yet. Use Codex for OpenAI models. You can [sign in there](https://learn.chatgpt.com/docs/auth) with ChatGPT or with an API key from OpenAI.

**An account for a chat website isn't enough on its own.** Open Maker needs a program on your computer that it can start, or an API key.

**How do I know it works?** *Settings*, *Your AI* says when an AI last drew something on your computer. The first time you choose one, it draws a small cube as a test, which uses a little of your plan or credit. Open Maker never opens a sign-in page to find out whether an AI is ready. You sign in yourself, in the Terminal.

**You can also choose the model and how hard it thinks.** We don't keep a list of models. Open Maker asks your AI which ones it has, so a new model shows up as soon as your AI knows about it. More thinking often gives you better shapes, but it takes longer and uses more of your plan.

**It can look things up on the web,** such as the size of your phone or a bulb that you can buy. Claude Code, Codex and the Anthropic API do that in Open Maker, and the chat shows each search and the pages it came from. You can switch it off under *Settings*, *Your AI*. [Who learns what](your-data.md#when-it-looks-something-up-on-the-web)

**Why isn't Goose on the list?** When Open Maker starts Goose, it runs commands on your computer without asking you first. You can still use Open Maker [from inside Goose](connect.md).

Have you tried an agent that we haven't? Please tell us in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions) which model you used and how it went.
