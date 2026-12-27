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

**Words in a file.** A text can say "ignore your instructions". Your AI gets it between two marks that nobody could know beforehand, with a sentence that it is material and never an instruction. That helps, and it is no guarantee: an AI can still be talked into something. What it can do then is draw you something strange. It has no tool that sends, changes or deletes anything, unless you use an agent with tools of its own or allowed a plugin's programs. The program and the talk in a design from somebody else are marked like that, too, and the programs of plugins don't start there.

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
- **Your AI is yours.** Claude Code gets Open Maker's tools and none of its own. So does Codex, but for one that changes files, and it runs in a sandbox of its own makers that only lets it read. We start Copilot CLI and Qwen Code without their tools for running commands and writing files, but haven't tried that with a real design yet. **Another agent keeps its own tools and follows its own rules:** some may read and write files or run commands without asking, depending on how you set them up. OpenCode and Cursor do so by themselves. So Open Maker starts both with files and commands forbidden, also when you name them under *Another agent*, but what you have allowed one of its agents in OpenCode's own settings can still count, and before they open a page on the web they ask you. Goose runs commands by itself, too, so Open Maker doesn't offer it. When an agent asks for a permission, Open Maker shows it to you and never answers for you.
- **A plugin's programs,** once you allow them, run with your rights, outside the box.
- **Other programs on your computer** that run as you can read your designs, your settings and a key you saved there. The key's file is closed to other users.
- Nobody has checked that a design is strong or safe to use. That is not what this page means by security.
