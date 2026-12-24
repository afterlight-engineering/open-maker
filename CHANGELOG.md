# What changed

## Not released yet

- Open Maker runs on Windows, from its source: `start.cmd`. Designs are drawn in a locked box there, too. It was tried on one computer with Windows 11, and [some things only work on a Mac so far](docs/install.md#on-windows-from-the-source).
- Photos up to 40 MB and PDFs are read on Windows, too, in the locked box. An iPhone's HEIC pictures aren't yet.
- A whole folder can be added for your AI on Windows, too. What is hidden there, and every link, is left out.
- AIs that npm installed as a script are found on Windows: Codex, Gemini CLI, Copilot CLI and Qwen Code.
- There is an app for Windows, with an installer. So far one has to [make it from the code](desktop/README.md#on-windows): it isn’t part of a release yet. Once it is, it brings new versions by itself, as on a Mac. Only one with other libraries needs a new installer.
## 0.1.4, December 2026

**New**

- Your AI can look things up on the web, such as how big a phone is or where the holes of a servo are. You see what it searched for, with the pages. It works with Claude Code and Codex, and you can switch it off under *Settings*, *Your AI*.
- Press *Put it together* under a design in several parts. Each part moves to its place, one step after the other, with a sentence that says what to do. *What you need* lists the screws, nuts, glue and tools to buy. Your AI writes the steps when it draws the design, or when you ask.
- Press *Push it*, take the design with the mouse, and push. You see whether it slides, leans or falls, with how many grams, and what would help. Put a phone, pens or a plant on it where they have a place. It's our estimate, not a test.
- The list at the left of *My projects* shows your designs too, not only the folders. Press one to open it, or drag it to another folder. The one you opened last is marked.

**Better**

- At the bottom of *My projects*, the way to the open folder appears only where it leads somewhere, with a folder sign before each name.
- *Archived* and *Deleted* stay in sight, however long the list above them is.
- When you ask for one colour for the whole design, your AI now knows which parts have a colour of their own and changes them, too. Before, it said that everything was green while one part was still red.
- The *Plugins* page is one calm list now. Each plugin says what it is for, what you added stands at the top, and a press on its line tells you the rest: who made it, its licence, and what it teaches your AI.
- When you removed a plugin, the page could say for a moment that something went wrong. It doesn't any more.

## 0.1.3, December 2026

**New**

- Press *In use* under a design to see it on a desk, at its true size and by day or at night. It can also stand on a window sill or the floor. If one of its sizes moves it, like a crank, it moves by itself.
- Ask your AI for a scene: "Make it breathe fire when the jaw opens", "Let it snow", "Put it on the desk beside a mug". It can add fire, smoke, steam, sparks, water, snow and lights.
- Save the scene as a film: 4:5, upright or wide.
- *My designs* is now called *My projects*, and it works like a file manager. A folder is a project: put the designs that belong together into one.
- In *My projects* you'll find the folders at the left, one bar at the top with *Back*, *Forward*, search, order and *New*, and the way to the open folder at the bottom. See your designs as pictures or as a list.
- Drop a design on *Archived* or *Deleted* at the left to put it there. *Undo* brings it back.

**Better**

- **OpenCode asks you first now,** before it runs a command, writes a file or opens a page. Until now it did so without a question.
- **Cursor can't read or write your files any more** when Open Maker starts it, nor run commands. Until now it could read and write them without a question.
- Cursor works again. Its newest version stopped before it began, because it didn't know Open Maker's folder.
- To delete the designs you chose, press ⌘⌫, as in Finder. ⌫ alone doesn't do it any more, because it was too easy to press by mistake.
- In a design with many parts, the names under *Only one part* in the *Download* menu were cut in half. Now you can read them.
- When a drive isn't plugged in, its folder says so. Before, it looked empty.
- In the app, the three buttons of the window stay in the middle of the bar when you change the window's size, on slow Macs too.

## 0.1.2, December 2026

**New**

- *My designs* is a file explorer now. Put folders into folders, as deep as you like, and see all of them at the left.
- Add as many folders as you want, from anywhere, even from a USB stick. Nothing is copied, and taking a folder out of the list deletes nothing.
- A new design is saved in the folder that is open.
- Move a design to another folder, even on another disk. It's copied and compared there before the old one goes to the Trash.
- Each part of a design can have its own colour. Your AI chooses them, or you press the dot beside a part in the *Parts* card and choose one yourself.
- The 3MF says which filament each part is, so you can print one colour after the other. You don't need a printer with several colours.

**Better**

- In Safari the menus with three dots closed before you could choose anything. Now they work.
- ⌘Z in a text field takes back what you typed, not one letter at a time.
- Rest on a button, and a short hint says what it does and which key does the same.
- The window for choosing a folder opens in your home folder, or where you chose one last. Before, it opened deep inside Open Maker's own files.

## 0.1.1, December 2026

**New**

- Moving a slider no longer makes a version by itself. *Reset* and *Save* appear as soon as something is different, and *Undo* takes back one pull at a time, with ⌘Z too. What you haven't saved is still there when you come back.
- Bend the joints of a design, such as the arms of the desk lamp, and *Save* keeps them that way.
- Whatever you do next uses what you see. Before a message to your AI, a download, a print or *Will it print?*, Open Maker saves your changes as a version.
- Cut through a design and you still see what was cut away, as a faint shadow. Move the cut with the arrow in the design, or click the spot where you want it. This also works when the parts are pulled apart.
- Plugins can add themes.
- *Filament colours* has its own card on the *Plugins* page, where you can switch it off.

**Better**

- In Safari the sliders stood still when you pulled them with the mouse. Now they move.
- Our own designs move along the first time you touch a slider, without a pause.
- If you send a message while a photo is still being read, it goes out by itself as soon as the photo is ready.
- When you choose a colour, the design steps back, so you can still see all of it.
- The list stays open when you leave a design.
- The blue tick beside your AI is gone. A sign says what kind of AI it is, and a mark appears only when something is wrong.
- *My designs* shows the name of your folder. Two buttons beside it open the folder in Finder or change it, right there.
- The settings, *My designs*, *Plugins* and the start page are tidier: everything lines up, and buttons and menus look the same everywhere.

**The Mac app**

- While something new is being downloaded, the menu says so and shows how far it is.
- The window's three buttons stand in the middle of the bar, whatever the size of the window or the text.

**Installing and updating**

- Updates no longer hang for minutes when one of GitHub's servers doesn't answer.
- When Open Maker can't check for updates, it tells you whether you're offline or GitHub has a problem. It tries again after ten minutes instead of six hours.
- Installing works behind a company proxy.
- RansomWhere no longer mistakes our starter designs for ransomware.

## 0.1.0, December 2026

Design real things with your own AI, on your own computer: say what you want, see it in 3D, change it, and get it made. This is an alpha. **Works on Macs today. Windows is next.**

- Say what you need, and your own AI draws it: Claude Code, Codex, Cursor, OpenCode, or another agent that speaks the Agent Client Protocol. A key from Anthropic is in, but nobody has tried a real one yet.
- Or stay in your own agent, such as Codex, Cursor or Claude Desktop, and let it use Open Maker: `open-maker connect`.
- Choose the AI, its model and how hard it thinks, right where you type.
- Bring photos, PDFs, texts and 3D files along, a whole folder, or a design of yours to go by. Your AI reads them and can't change them.
- Type a slash for the commands, such as `/check` or `/download 3mf`.
- Change sizes with sliders or by typing, and the design moves along with your hand. Point at a spot and say what should be different there, or change the code. After a change the AI says in one sentence what is different, and *Undo* stands beside it. Every version is kept.
- Take a first look at whether it prints, with each number that was measured. Download it as STL, 3MF or STEP, or have Afterlight Engineering print it.
- Make things of several parts: a list with an eye for each, pulled apart with one slider, a lid that opens, how much air is between them, and all of them side by side in one 3MF. Or things that move right off the bed, such as a lid on a hinge.
- Seventeen designs of ours to start from without an AI, each with its sliders, and among them a desk lamp in nine parts. They come from our server at the first start, signed by us, and stay on your computer.
- Your designs are plain files. Choose the folder they are kept in, take them along when you change it, and sort them into folders of your own. Rename, duplicate and archive them. What you delete stays under *Deleted* until you remove it for good.
- Write down once what your AI should always know, such as which plastic you print in: *Settings*, *My workshop*.
- A lemon is yellow and an elephant grey: each design comes in the real filament nearest to its colour, in plain PLA, until you choose or say another one.
- See your design in the colour of a real filament: 92 makers, Bambu Lab and Numakers first. Star the ones you own, or ask your AI for one by its name.
- Plugins, in the format of Claude Code and Codex.
- Eight themes, each for day and night, and your own from any four colours. What could not be read is moved until it can.
- One command installs it. New versions come by themselves, and one press starts them.
- No account, and nothing that you type or design is sent to us, unless you want us to print it.

**It can't do yet:** things in several colours, more than twelve named parts, and electronics. It doesn't measure thin walls or strength, and on an Intel Mac nobody has tried it.

**Something broke or came out odd?** Open an [issue](https://github.com/afterlight-engineering/open-maker/issues/new/choose), with the design's program (*View code* in Adjust).

**Licence:** [PolyForm Shield 1.0.0](https://polyformproject.org/licenses/shield/1.0.0). Free to use, also at work, except for a product that competes with ours. What you design is yours to sell, and the licence says so at its end.
