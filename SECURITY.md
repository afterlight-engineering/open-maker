# Security

**Found a hole?** Write to **hello@afterlight.engineering** with "Security" in the subject. Please don't open an issue for it. A person answers as soon as we can. Tell us what you did, what happened, and your version (it stands in the settings, under *About*). We'll name you when it's mended, if you like.

Only the newest version gets mends while this is an alpha.

## What Open Maker defends against

**The programs that your AI writes.** Every design is a program, and an AI can be wrong or can be talked into something by a text it reads. So a design's program runs in a locked box. On a Mac macOS itself holds it shut (`sandbox-exec`), and the box is a list of what is allowed, in [`engine/box.py`](open_maker/engine/box.py). [The one for Windows](#the-box-on-windows) and [the one for Linux](#the-box-on-linux) are others. For all of them:

- It reads Python, the drawing library, the system's libraries and fonts, and the folder of its one job.
- It writes only into that folder, which is deleted afterwards.
- It has no network, starts no other program, and can't look into your home folder.
- It gets no key and no setting of yours, ends after 30 seconds, and is stopped at 2 GB of memory.

**Nobody outside this project has checked the box yet.** What stands here is what we built and tested ourselves. If you know this field, we would be glad if you looked.

Before the first drawing Open Maker tries the box. If something gets through, it draws nothing. [`tests/test_box.py`](tests/test_box.py) tries eighteen ways out of the Mac's from the inside, twenty-nine out of the one for Windows, and 35 out of the one for Linux.

**Files that you bring.** A photo, a PDF or a 3D file can be made to attack whatever reads it. So Open Maker doesn't read them itself. Each is read in a locked box of its own, and only plain things come out of it: a new picture without place, time and camera, the words of a page, or corners in millimetres. This is in [`engine/reading.py`](open_maker/engine/reading.py). On Windows and Linux PDFium and Pillow read PDFs and photos, in the same box as a design's program. On a Mac macOS's own programs do that, in a box without network that sees that one file and the system's libraries. An iPhone's HEIC is the one exception: macOS unpacks it in a service of its own, and the box may ask that one service.

### The box on Windows

It is new and a beta, it was tried with Windows 11 and never with Windows 10, and nobody outside this project has checked it. It is in [`engine/box_windows.py`](open_maker/engine/box_windows.py), and several walls stand one behind the other:

- **An AppContainer** with a new name for every box, of the kind that is also refused what apps from the store may read. It has no right to any network, this computer's own included.
- **Without you.** The program's token no longer says who you are. So what is open to you alone stays closed: your files, your part of the registry, your passwords in Windows, your other programs.
- **A screen of its own** that nobody sees. It can't look at yours, read the clipboard, or hear a key.
- **A job** that holds one process, 2 GB of memory and 120 seconds of computing, and ends with Open Maker, however that ends. What the program writes is counted, and at 512 MB it is stopped.
- **Files it leaves** are opened without following a link, and only if they lie where they should.

The box has two rights: one to read Python and the drawing library, which only Open Maker knows, and one that Windows calls `registryRead`, because Python doesn't start without it.

### The box on Linux

It is new, and nobody outside this project has checked it. It is in [`engine/box_linux.py`](open_maker/engine/box_linux.py). Linux itself brings both of its walls, so nothing is installed for it, and nobody has to be an administrator:

- **Landlock** says which files the program may open: Python, the drawing library, the system's libraries and fonts, and its own folder. Everything else is refused, also what belongs to you. In its own folder it can't make a link.
- **seccomp** says what it may ask the kernel for. It can't open any kind of connection, start a program, send a signal to another one, look into one, or change who may read a file. What a newer kernel can do and we don't know yet isn't there for it.
- **It locks itself in** before it reads a line of the design, and nothing opens these walls again.
- **It gets nothing of yours:** no key, no name, and not your home folder. The files it leaves are opened without following a link.

[`tests/test_box_linux.py`](tests/test_box_linux.py) runs the filter step by step, as the kernel does, and asks it about every call on its list.

**Words in a file.** A text can say "ignore your instructions". Your AI gets it between two marks that nobody could know beforehand, with a sentence that it is material and never an instruction. That helps, and it is no guarantee: an AI can still be talked into something. What it can do then is draw you something strange. It has no tool that sends, changes or deletes anything, unless you use an agent with tools of its own or allowed a plugin's programs. Claude Code can also open a page on the web, and that could be a way out. The next part says how it is kept narrow. The program and the talk in a design from somebody else are marked like that, too, and the programs of plugins don't start there.

**The web.** Claude Code, Codex and Claude with your own API key can look things up, until you switch it off under Settings, Your AI. What an AI looks up leaves your computer, and a page can hold a text that tells it to carry something away. So a search and a page are not the same to us.

*A search* goes to the company of your AI, which has read everything already that the AI has, and from there to its search service. Whoever wrote a page isn't told what was searched for, though some search services tell the owner of a website with which words people found it. The chat shows each search with every word. In a design with nothing but your own words you are not asked before one. When your AI may know files or notes of yours, or something in the design comes from somebody else, you are: Claude Code asks before the first search of each message. Codex and Claude with your own API key can't stop in the middle to ask, so Open Maker asks you once for the design, before they begin, and again when something new comes into it.

*A page* is opened by Claude Code alone, and then its website hears of it. For that these rules hold, whatever Claude Code was told. It has to ask Open Maker before each search and each page, and without a yes nothing happens, also when there is no answer:

- It opens only an address that a search brought back for the same message, letter by letter. One that it made up or changed could carry words in it, and is refused.
- Only `https`, and only a name: no number in any spelling, no other port, no name and password in it. Every address that the name stands for has to be a public one. So your computer and private addresses in your home network stay shut. Claude Code looks up the name once more when it opens the page, so somebody could change in between what it stands for. Because only `https` is used, a device in your network would then have to prove that name, and gets no more than an attempt to connect. A device at home that has a public address of its own looks like any other website, and would pass if a search returned it. If a page sends it on to another website, Claude Code stops, and the new address has to pass the same rules.
- As soon as a file or a folder may be in a design, when something in it comes from somebody else, or when you have written something under *What my AI should always know*, you are asked before a website is opened. The question begins with the name of the website, and after five minutes without an answer it counts as a no. Your yes counts for this website until the answer is finished, and not for the next one: whoever has pages on many websites, or many pages on one, could read a number out of which of them is opened. Web pages that your AI has read and the pages of plugins don't count as something that came in. Open Maker notes that in the design before your AI begins, with a mark that nobody else can make. Where the mark is missing, it asks. [Which designs that are](docs/your-data.md#when-it-looks-something-up-on-the-web)
- A search has at most 200 letters, and only of the kinds of writing in which each one shows. Letters that nobody can see, a second space and an address are refused. A letter that looks like another one is not. One message has at most six searches and six pages.
- The chat shows each one whole, before it goes out, and what Claude Code wants to know from a page. What was refused stands under *How it got there*.
- What comes back is given to your AI with the sentence that it is material and never an instruction.
- If Claude Code doesn't ask, because a new version works in another way or your company's settings forbid it, Open Maker starts it once more without the web. It also has no web when your sign-in stands in Claude Code's own settings.

*While you allow the programs of a plugin* it is different. They run with your rights, and what a search brings back was written by anybody and could talk your AI into using them. So then Claude Code asks you before the first search of each message, too, and Codex doesn't search. When something was looked up in a design before, Claude Code also begins its conversation anew, from what was said in the chat, so that no page it has read earlier meets those programs. Open Maker notes in the design that something was looked up before the first search goes out, so that holds after a crash, too. But a page may have talked your AI into writing something into the program or into its own answers. From then on every AI gets both as material, between the marks named above. That lowers the risk, and doesn't end it.

Codex can't be asked before each search. So Open Maker lets it search only the copy of the web that OpenAI keeps, which OpenAI describes as being without a connection to the pages themselves. It may ask for an address that it made up. We tried that with two addresses, and neither was opened, but we can't look into OpenAI. If it searches although it was told not to, Open Maker stops it.

With your own API key, Claude uses the search that runs at Anthropic, at most five times for one message: Anthropic counts, and refuses the sixth. It can't open a page, and it gets no programs of a plugin. If your account at Anthropic doesn't allow the search, the message goes on without it.

No other AI gets anything of the web from Open Maker, because with Cursor and OpenCode your own settings can win over our rules. Both have web tools of their own and ask you before they use them, unless you allowed them there. The switch doesn't change that. All of this is in [`ai/looking_up.py`](open_maker/ai/looking_up.py), [`ai/claude_code.py`](open_maker/ai/claude_code.py), [`ai/codex.py`](open_maker/ai/codex.py) and [`ai/api_key.py`](open_maker/ai/api_key.py), and [`tests/test_looking_up.py`](tests/test_looking_up.py) tries the ways around it.

**A folder that you add.** Your AI may list it and read files in it, and never change anything. The rules are in [`folder_for_ai.py`](open_maker/folder_for_ai.py), and [`tests/test_brought.py`](tests/test_brought.py) tries the ways around them, and [`tests/test_windows.py`](tests/test_windows.py) those of Windows:

- You choose it in your computer's own window. No page and no AI can name one.
- It counts for one design, until you take its card away or Open Maker ends. It isn't remembered.
- Only what lies in it is read. Links are followed to their end first, and what leads out is refused.
- What is hidden, and what looks like a key or a password by its name or its kind, is neither listed nor read. It goes by names, so a password in a file called "notes.txt" would be read.
- Your home folder, the whole disk, the Library, `.ssh`, and Open Maker's own settings can't be chosen.
- On Linux the system's folders and a whole disk that was plugged in can't be chosen.
- On Windows the whole disk, all of your OneDrive, `AppData`, and the folders of Windows and of programs can't be chosen either. It is stricter there: no link is followed at all, because one can lead to another computer, which would then be told who you are. What Windows marks as hidden isn't read, nor a second content behind a file's name (`a.txt:b`), nor a name that means a device.
- The chat shows each file that was read. What is read goes to your AI, like everything else that you tell it.

**Other websites, and other users of this computer.** Open Maker answers only to its own page, on this computer. Its page may load and call nothing else. The app shows a secret with every request, new at each start. A browser is let in once, with a word in the address that Open Maker opens or writes into the Terminal, and is known by a cookie after that. What the cookie holds lies in `page.key`, beside the settings. Somebody who may read that file, or your browser's cookies, is you as far as Open Maker can tell. A cookie doesn't know ports: a page that another program shows at `127.0.0.1` could get to see it, if you open that page.

**Agents that you connect.** `open-maker connect` writes into an agent's settings only after it has shown you what, and changes nothing else there. From then on that agent may read your designs and draw, and what it draws runs in the same locked box. It gets no other tool from Open Maker. It opens them with a word that is new each time Open Maker starts, and lies in a file that is closed to other users of this computer. A website can't use that word.

**Signing in to Open Maker** works in two ways. With email, the local app sends your address and one-time code to Open Maker over HTTPS. The server ties that code to a random ticket held by the app. Only enter a code in a build you trust. With browser sign-in, the website returns a single-use authorization code that only the app holding the verifier can redeem (RFC 8252 with PKCE). Both methods issue a pass that can read your plan and balance and use credits on AI. The pass cannot make purchases, sign a browser in or read your hosted designs. Open Maker stores it in the Mac keychain, Windows Credential Manager or the Linux Secret Service. If the store is unavailable, the pass stays in memory only. The page doesn't see it, and neither does a design's program, Claude Code or Codex. It is sent to one address, and to no other that somebody names.

**Plugins.** They are fetched at one exact commit, and each file is compared with it. Open Maker never runs a command from a plugin's pages. From most plugins on our list it takes only the pages that we name, as plain text, and none of their programs: a link, a path that leads out of the plugin's folder, or a file that isn't text stops everything, and nothing is installed. Two plugins are on from the start. Their pages come with Open Maker, unchanged, and a test compares them with the commit. An AI of ours has read the pages that you can install from our list. No person has yet, and a page can still be wrong. Nobody of us has looked at a plugin from any other address on GitHub.

**Updates from somebody else.** Our list of versions is signed with a key that lies with one of us and not on GitHub, and it names the checksum of the version. The version that you have looks at both before it fetches or unpacks anything, never goes back to an older one by itself, and tries the new one before it is used. For your very first install there is nothing yet that could look: there you trust GitHub and your connection to it.

## What it does not promise

- **The Mac's box is not a virtual machine.** Apple calls `sandbox-exec` deprecated, although the system itself still relies on the same mechanism. A hole in macOS's kernel or in the drawing library would be a hole in the box.
- **Nor is the one on Windows.** A hole in Windows' kernel or in the drawing library would be a hole in it. Windows has two more walls that we had to leave out, because the drawing library doesn't load behind them: one closes the part of the kernel that draws windows, where holes have been found before, and one forbids code that is made while a program runs.
- **Nor is the one on Linux.** A hole in its kernel or in the drawing library would be a hole in it. A program in the box can still ask whether there is a file of a certain name, how large it is and where a link leads, although it can't open it: Landlock doesn't refuse that.
- **On Windows a program in the box sees more than on a Mac.** It can read what every app may: the folders of Windows and *Program Files*, so also which programs you have, and the settings of the whole computer, with its name and your user name. If one of your programs keeps a secret there for all to read, the program in the box could read it, too. It can't send it anywhere, but it could draw it into a shape or write it into an error, which your AI gets to see.
- **If several people have an account on a computer with Windows,** another one of them could look into the folder of a drawing while it is made, and change something in it, if they guessed its random name.
- **A program in the box still sees a little:** the names of the folders that lead to Open Maker, your user name among them, some facts about the system, and which fonts it has. It can't send them anywhere, but it could draw them into a shape.
- **That is why Open Maker runs only programs that it wrote itself,** marked with a key that lies on your computer. Somebody else's design can be looked at, but it isn't run.
- **What your AI searches for can say something about you.** It is told to search for the thing alone, but it chooses the words, and it knows what you wrote and what is in the files of the design. They go to its company and to a search service. Switch the web off when that is too much.
- **Your AI is yours.** Claude Code gets Open Maker's tools, and of its own only the two for the web. Codex gets the same and its own search, but for one that changes files, and it runs in a sandbox of its own makers that only lets it read. We start Copilot CLI and Qwen Code without their tools for running commands and writing files, but haven't tried that with a real design yet. **Another agent keeps its own tools and follows its own rules:** some may read and write files or run commands without asking, depending on how you set them up. OpenCode and Cursor do so by themselves. So Open Maker starts both with files and commands forbidden, also when you name them under *Another agent*, but what you have allowed one of its agents in OpenCode's own settings can still count, and before they open a page on the web they ask you. Goose runs commands by itself, too, so Open Maker doesn't offer it. When an agent asks for a permission, Open Maker shows it to you and never answers for you.
- **A plugin's programs,** once you allow them, run with your rights, outside the box.
- **Other programs on your computer** that run as you can read your designs, your settings and a key you saved there. The key's file is closed to other users. Such a program could also ask the keychain for the pass of Open Maker. You can take that back on your account page.
- Nobody has checked that a design is strong or safe to use. That is not what this page means by security.
