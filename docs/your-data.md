# Where your designs are stored, and when Open Maker goes online

**Your designs** are normal files in a folder called `Open Maker`, in your home folder. For each design you'll find the program, the STL, the conversation, and a STEP file if you saved one.

**A folder is a project.** Put the designs that belong together into one folder, in *My projects* or in Finder. They're real folders, and you can put folders into folders, as deep as you like.

**Add folders from anywhere,** even from an external drive: press *Add folder* in *My projects*. Nothing is copied or moved. Open Maker only writes one small hidden file into the folder, `.open-maker.json`, so that it knows it again. When you take a folder out of the list, nothing in it is deleted. When its drive isn't plugged in, it stays in the list and waits.

**Move a design to another disk,** and Open Maker copies it and compares the copy before the old one goes to the Trash, or on Windows to the Recycle Bin.

**Keep all new designs somewhere else:** choose the folder under *Settings*, *Folder*, and take your designs along if you like.

**Tell your AI once what it should always know,** for example which plastic you print with. Write it under *Settings*, *My workshop*. It's saved as `For my AI.txt` in the first folder of the list, and your AI gets it with every message.

**Your printer** is kept in Open Maker's settings. On an explicit request to import a printer, Open Maker reads which printer Bambu Studio or OrcaSlicer is set to, and how large it prints. Your AI gets the chosen dimensions and, for listed printers, the model. Nothing else from these files leaves your computer. [More about that](printers.md)

**What you attach** goes to the AI you choose, through our server if you choose Open Maker. Files are copied into the design's folder. From a photo we only keep the picture, without the place, the time or the camera. A folder isn't copied. Your AI can read it for this one design, until you remove its card or close Open Maker. [Here's what it never reads.](../SECURITY.md)

**You don't need an account.** Open Maker doesn't collect any statistics. We only see what you type or design if you choose Open Maker as your AI provider or ask us to print something.

## When Open Maker goes online by itself

- **When you install it.** It downloads Open Maker, Python and the drawing library, about 170 MB.
- **For our own designs** on the start page. They come from our website, `afterlight.engineering`, the first time you open Open Maker. After that it checks once a day whether there are new ones. They're saved on your computer, so they also open without internet. Our website sees your internet address, as every website does, but Open Maker doesn't send anything about you or your designs. You can switch off the daily check in the settings and keep the designs you have. We sign the list, and Open Maker ignores anything we haven't signed.
- **When you install a plugin.** It's downloaded from GitHub. Some plugins, such as MCP for Blender, also start a program, and only after you allowed it. You put that program on your computer yourself, or it is downloaded from PyPI, npm or its own page on GitHub. It runs with your rights, and may use the internet by itself.
- **When you install a slicer, an AI, or Node.js or uv here.** That only happens when you press *Install*, *Update* or *Sign in*. A slicer comes from its makers' page on GitHub, in a version that we chose. Open Maker compares it with its checksum and starts it once before it counts as installed. Node.js and uv, which some plugins run on, come from nodejs.org and GitHub in the same way. Only Open Maker uses them. An AI comes through the installer of its own makers, such as Anthropic or OpenAI, which always brings their newest version, so there's no checksum for it. These websites see your internet address. Open Maker sends them nothing else. Under *Settings*, *Programs* you see what is there, and you can remove whatever Open Maker put there itself.
- **For new versions of Open Maker.** When you open the page, and every six hours while it's open, Open Maker gets our list of versions from GitHub and compares it on your computer. If GitHub doesn't answer, it tries again after about ten minutes. When there's a newer version, it downloads that as well and tries it out in the background. That's about 3 MB, or more if one of the libraries is new. You get it when you click *Relaunch to update* or the next time you start Open Maker. GitHub sees your internet address, but nobody finds out which version you have. You can switch this off under *Settings*, *Updates*. Then nothing is checked or downloaded until you click *Check now*.
- **For a newer app, if you use the app.** It looks at the same list, a minute after it starts and then every six hours. The same switch turns that off. The app always asks before it downloads a new one, because that's a few hundred megabytes.

## View in AR

*View in AR*, above a design, shows it in your room through the AR of an iPhone or iPad. Open Maker listens to your local network only after you open *View in AR*. Until then it answers this computer alone. Then a phone on the same Wi-Fi, with the code or the link, can open one page and one file: the version that you see, as USDZ. It can't reach your folders or any other design. The address holds a random word, so only someone who has the code finds it. It stops when you press *Stop*, when you open another design or close Open Maker, and after 30 minutes. Open Maker sends nothing over the internet for it. Your iPhone or iPad opens the file in its own viewer, Quick Look. Android isn't there yet: its AR only opens from a secure web address, and Open Maker doesn't have one.

## Your AI

**Choose Open Maker as your provider** to use your credits. You can enter your email and a one-time code here, or sign in with Google in your browser. It works on our server: what you write, the files and pictures you add, the design you're working on with its chat, and what your AI should always know go there, and on to the maker of the model that answers. All your other designs stay on your computer. Your sign-in stays in the Mac keychain, Windows Credential Manager or the Linux desktop keyring. On Linux, the app uses secret-tool. If the store is unavailable, you sign in again when you reopen Open Maker. It's only good for this AI, and you can take it back on your account page. [Our privacy page](https://open-maker.app/privacy) says how we treat what you send.

**Any other AI has its own connection.** If you use the Anthropic API, Open Maker sends your messages to Anthropic with your own API key. If you set up an OpenAI-compatible API, your messages and its API key go to that base URL and nowhere else. When you write the base URL of another server there, the API key from before is forgotten. A base URL with http:// only works for this computer and your own network, because anybody on the way could read along. An `OPENAI_API_KEY` that the Terminal knows is for the base URL in `OPENAI_BASE_URL`. Without that one it is for OpenAI, once you have saved OpenAI's base URL in the settings. To show you which models you can choose from, Open Maker starts the AI on your computer and asks it, or asks the base URL you wrote. The AI may then check with the company behind it, but nothing you wrote is sent along.

### When it looks something up on the web

![A stand for an iPhone 17 Pro. The chat says which size it used, and lists the search and the websites it came from](made/see-search.webp)

**Claude Code, Codex and the Anthropic API can search the web** in Open Maker, for a bulb that you can buy or the size of a phone. Don't want that? Switch it off under *Settings*, *Your AI*. Then they are started without the web. If one is at work just then, Codex and the Anthropic API are stopped at once. Claude Code finishes its answer, and gets no further search and no further page, also when you had just been asked about one. The switch is for these three. An OpenAI-compatible API gets no way to search from us. OpenCode, Cursor and other agents can have web tools of their own. They ask you before they use them, unless you allowed them in their own settings.

**The chat shows all of it,** under *Looked up on the web*: the words of each search, the pages it came from, and for Claude Code the whole address of each page that it opened and what it wanted to know from it. More than three fold up behind the answer, and one press opens them again. This is who learns what:

| Who | With Claude Code | With Codex | With the Anthropic API |
| --- | --- | --- | --- |
| The company behind the AI | Anthropic: the words of each search, each page it opens, and what it wants to know from that page. Claude Code also asks Anthropic whether that website is known to be harmful | OpenAI: the words of each search, and each page it reads | Anthropic: the words of each search |
| A search service | The words of each search. Anthropic passes them on | OpenAI says that Codex searches a copy of the web that OpenAI keeps. It doesn't say who helps with that | The words of each search. Anthropic passes them on |
| Whoever turns names into addresses for your computer, mostly your internet provider | The name of the website, before Claude Code opens a page | Nothing | Nothing |
| The website of a page | Your internet address, which page was opened, and that a program of Claude did it. Your computer opens the page | Nothing, as OpenAI describes it. Codex reads the page in that copy | Nothing. No page is opened |
| We | Nothing | Nothing | Nothing |

**With the Anthropic API, a search costs money:** Anthropic takes one US cent for each, and what it brings back counts as text that Claude reads. A message has at most five, and Anthropic refuses the sixth.

**Your AI chooses the words of a search.** It knows what you wrote to it, also under *What my AI should always know*, and what is in your files. It's told to search for the thing alone, for nothing out of your files, and for nothing that you said about yourself, except your country when you want to buy something. An AI can get that wrong, so words of yours can be in a search. They go to the company of your AI, which has them already, and to its search service. So you are asked before a search in the designs that the next list names: by Claude Code once for each message, and with Codex or the Anthropic API once for a design, until you close Open Maker or add something to it. In every other design you aren't asked.

**You are asked before a search, and by Claude Code before it opens a website, too,** when something else has come into the design, or when you have written something under *What my AI should always know*. One yes counts for this website until the answer is finished. That goes for a design:

- that you've added a file, a folder or another design to, also when you've taken it away again, and for every copy of it
- that another agent has worked on, or any AI while you allowed a plugin's programs, because those may have read files by themselves
- whose program you've pasted or changed by hand
- that comes from somebody else, or whose program or chat was changed outside Open Maker
- that is from before Open Maker 0.3.0, because we can't know any more what came into it

Web pages that your AI has read and the pages of plugins don't count here. In a design with nothing but your own words it searches and opens a page without asking. Codex and the Anthropic API open none.

**While you allow a plugin's programs,** Claude Code asks you before the first search of each message, too, and Codex doesn't search. Those programs run with your rights, and a text from the web could talk your AI into using them.

**It can't open just any address.** Claude Code opens only a page that a search has just brought back for the same message. An address on your computer, or a private one in your home network, is refused. [What that protects you from, and what it doesn't](../SECURITY.md)

## Having something printed

*Order a print* saves your file and opens [our website](https://afterlight.engineering/custom) in your browser. We only get what you attach and write there, and only once you send it.
