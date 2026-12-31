# What changed

## Not released yet

- **Going back.** Older readers decline projects saved with newer controls and assembly features. Close all versions and read [Going back safely](docs/install.md#going-back-safely) before switching.
- **Assembly previews.** While dragging, the view starts at lower resolution to avoid resizing during movement. The full view returns on release.

- **Assembly sliders.** Stationary rows of parts can draw together during a drag. After release, each piece is selectable as before. Large assembly edits can reuse validated coordinates when preparing the finished view.

- **Slider updates.** A slow frame is less likely to interrupt a drag with an extra build. When a size changes, the simpler preview can stay visible until the finished drawing arrives. The page can now receive the same mesh in a smaller binary response.

- **Rounded lofts.** The optional fast mesh follows steep flutes more closely near the mouth. Existing saved meshes stay as they are. Check fitted surfaces again when you rebuild an earlier fast version.
- **Dragging assemblies.** The viewer requests fewer intermediate builds and can show simpler surfaces during motion. Releasing the slider restores full detail. The CPU can prepare the next drawing while you move the slider.

- **Drawing on the CPU.** Simple assemblies can start drawing sooner. For some hollow lofts, *View code* offers a faster mesh as a new version. Check the rim and walls before printing. For this option STEP now uses the same wall and rim samples. Export again to get the updated surface. Previously saved files stay intact.
- **Slider previews.** On slower displays, detailed surfaces use fewer triangles and the contact shadow can pause until release. The finished view restores both.

- **Rounded rims.** Some hollow lofts can now finish both edges of their lip. When you change a saved size, an edge that previously stayed sharp may come out rounded. Check the rim on the rebuilt version before relying on a close fit.
- **Bottom thickness.** An edit can protect the material under a chosen point on a flat floor. In an assembly, name the piece to check.
- **Small STEP models.** Curved references can show a more detailed mesh when there is room to draw it. The extra pass can take longer to open. Separate sheets stay visible in reference pictures and no longer count as open edges in the solid check.
- **Motion.** Additional checks look for obstructions between joint positions. Small obstacles can still fall between samples.

- **Sliders can say what they measure.** New designs can show millimetres, degrees or percentages in any language. Counts such as the number of holes stay whole. Older designs still work. *Adjust* also tells you when a corner had to be smaller to fit.

## 0.3.2, December 2026

- **Designs can have more than twelve named parts.** You can preview, save and export each piece by name. Large designs still need to fit within the available drawing time and memory.

## 0.3.1, December 2026

- **Slice with Open Maker** now checks your print settings before slicing and reviews the G-code summary afterwards. If you prefer to keep both checks local, choose **Slice without AI**.

## 0.3.0, December 2026

- **The Mac app is signed by Wular Ltd and notarized by Apple.** You can open the downloaded app without choosing *Open Anyway* in System Settings.
- **Use the same credits on your computer and on the web.** Choose *Sign in for credits* in the sidebar, or keep using your own AI without signing in.
- **See your design in your room at its real size.** Choose *View in AR* and scan the code with an iPhone or iPad on the same Wi-Fi.
- **Prepare a print on your computer.** Use OrcaSlicer or Bambu Studio to slice one or more plates, inspect the layers and save the printer files. [How to slice a design](docs/local-slicing.md)
- **Your AI looks things up on the web.** Say "a stand for my iPhone 17 Pro" or "a lamp for a light I can buy", and it finds the real size and uses it. It works with Claude Code, Codex and your own Anthropic API key, from the start. The chat shows each search, and the pages it came from. When it may know files or notes of yours, you’re asked before it searches. You can switch it off under *Settings*, *Your AI*. [Who learns what](docs/your-data.md#when-it-looks-something-up-on-the-web)
- **Every design has a slider for its size.** *Size* is the first one under *Adjust*, also in the designs that you have already. It makes all of it larger or smaller, from 50 to 200 %, and you can type any number from 5 to 2000. The design follows your hand, and *Undo*, *Reset* and *Save* work as with the other sliders. Your files come out in that size, and *Will it print?* looks at the design as large as you'll print it. Holes for a screw or a phone grow along too, and a line says so.
- **Your AI chooses better sliders.** First comes what you'd change first, such as how tall or how many. Then what it has to fit, such as your phone. Walls and gaps are only there when strength or a fit depends on them.

## 0.2.0, December 2026

- **Every plugin has its own name now,** the one its author gave it, with a picture, who made it, what it is in plain words and one thing to ask for. *Bent sheet metal* is text-to-cad again.
- **Twenty plugins are new.** Fourteen connect your AI to a program on your computer: MCP for Blender, Autodesk Fusion MCP, Sculta, SolidCraft, FreeCAD MCP, SolidworksMCP-python, RhinoMCP, OpenSCAD MCP, OrcaSlicer MCP, PancakeSlicer, Bob, Mesh Repair MCP, KiCad MCP Pro and PlatformIO MCP. They start it only after you allowed it, and Open Maker shows you the exact command first.
- **Six teach your AI something:** MuJoCo, tscircuit, atopile, Amagine3D, Bambu Studio AI and mcu-skills. text-to-cad has two more pages.
- **Open Maker tells you when a plugin could help.** Write about Fusion, a Gridfinity bin or a shelf for 5 kg, and one line beside the box names the plugin for it. One press adds it, or shows you what it needs. Nothing is added by itself, and one that you send away doesn't come again.
- **In a design from somebody else the programs of your plugins stay off,** and your AI knows that what was said there isn't from you.
- **A plugin that you added stays.** When two Open Makers were open, such as the app and the one in the Terminal, one could take away what you had added in the other.
- **Open Maker runs in your browser, too,** at [open-maker.app](https://open-maker.app), with an AI that is already there. The code for it is part of Open Maker now. On your own computer nothing changes.
- **Open Maker runs on Linux:** Ubuntu 22.04 and newer, as an app and from the Terminal. Every design is drawn in a locked box there, too, which the kernel of Linux holds shut. [How to get it](docs/install.md#on-linux). [JeevanV24](https://github.com/JeevanV24) made that.
- **On a phone** the design has the upper part of the screen, and Adjust and the chat come as one sheet from below.
- **What Claude or another agent designs for you opens in the app,** if you have it, and otherwise in your browser. The app starts for it when it is closed. While you're in the middle of something there, it stays where it is, and a line says that the design is ready.
- An open design goes on by itself when an agent outside changes it: the new version, the chat and the list.
- On Windows, `open-maker connect claude-desktop` finds the settings where Claude Desktop keeps them now.
- On Windows, Open Maker finds Cursor, the Codex app, and Codex and Qwen Code from their own installers. And *Look again who is here* finds an AI that you installed while Open Maker was open.
- An AI that draws, looks and checks in one go gets all of its tries. Until now it had to give up after two drawings that failed.
- People, animals and characters are drawn smooth, unless you ask for facets.
- *Have it printed* is called *Order a print* now, and *Notices* in the settings are *Notifications*.
- An agent in which you sit, such as Claude Code, shows what each tool is called, and knows which of them replace something. It hears nothing about our printing service or our plans.
- **A picture is only seen when all of it is there,** and then comes softly. When one doesn't come, Open Maker asks for it again by itself, and there is never a browser's empty square or a shadow without its design.
- When your computer goes off while Open Maker is installed for the first time, or while it brings a new version, it begins afresh the next time. Until now it could go on failing.

## 0.1.6, December 2026

**Safer.** We looked through all of Open Maker for holes and mended several. Please update today.

- **In a browser, Open Maker lets each browser in once.** It opens its page by itself, as before. For another browser, take the address that stands in the Terminal. If a second browser had the page open during the update, it needs that address, too.

**Nothing gets lost**

- A message that you had typed halfway is still there after an update.
- A first message that can't be sent is back in its field. So is what you had typed when you opened another design meanwhile, or changed in the code.
- **Two Open Makers at once,** such as the app and the one in the Terminal, keep each other's versions.
- What you make lies on the disk before Open Maker counts on it. After a power cut a design is there as it was saved last.
- When what was said in a design can't be read any more, it is put aside, and not written over.
- When you open one design right after another, the last one counts, and your next message goes to the one that you see.
- On a computer that can't show 3D, only the view is missing. You can go on designing and download it.

**What it says about a print is right in more cases**

- Parts made of several solids that overlap are measured like any other. Until now it could say that two parts fit where they were in the same place.
- A thin pin with no air around it is pointed out. It was said that nothing holds it.
- A flat face that lies at an angle shows its own length and width, and no longer those of the box around it.
- A shape that is turned inside out is said to be so.

**Better**

- When you make a narrow window wide or full screen, the page stays. Until now it went blank. [badasuhas](https://github.com/badasuhas) found that and mended it.
- *Stop* works from the first moment, also while an agent is still starting.
- When an agent asks whether it may do something, you see more of what it wants.
- Claude Code can sign in through its own settings, such as the gateway of a company, also when your usual sign-in has run out. The chat and the settings say so then, because another account may be charged. [FaisalST32](https://github.com/FaisalST32) made that.
- Codex no longer searches the web from Open Maker.
- Copilot CLI and Qwen Code get all of Open Maker's tools. Five were missing.
- One damaged design doesn't hide the others any more, and a folder may have any name, also “²”.
- On Windows a version that needs a new app says so and leads you to it. Until now that looked like a failure.
- On Windows designs with files that may only be read, such as those from a zip, can be moved and deleted. And *Another agent* takes a path of Windows, such as `C:\Tools\agent.exe`.
- `npx open-maker` works on Windows too: it brings the app, checks that it's really ours, and installs it.

## 0.1.5, December 2026

**Open Maker is open source now**

- Its licence is the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). Until now it was PolyForm Shield, which didn't allow a product that competes with ours. Now you may build one, if you give its source code to the people who use it, under the same licence.
- This holds for every earlier version, too. Whoever has one of them under PolyForm Shield may also stay with that.
- What you design is yours, as before, and you may sell it. That stands in [PERMISSIONS.md](PERMISSIONS.md) now.
- [Our name and our logo](TRADEMARKS.md) aren't part of the licence. A version of your own needs its own.
- *About*, in the settings, leads to the source code of the version that you have.

**Better**

- **Push it shows what it is for.** When you open it, a small hand gives your design one gentle push, with the same sums as yours. Once you have pushed one yourself, it stays away.
- **With your own Anthropic key, *Stop* stops.** Until now it could happen that nothing moved any more, and the design stayed "still working" until you started Open Maker again.
- **Write on while your AI works.** What you send then waits under the talk, and goes off by itself as soon as your AI is done: all of it together, so it's one drawing. Until then you can change it or take it away. If your AI asks something, was stopped or went wrong, it waits until you press *Send now*.
- **Your AI knows what Open Maker can do.** Ask for a film that you can post, and it makes the scene and says where *Save as a film* is. Ask what comes next, and it says what we plan. When something can't be done here, it says so in a sentence and offers what does work.
- When something goes wrong with your key, Open Maker says what it is and what to do: the account has no credit left, a limit is reached, Anthropic is busy, or the line broke off. A key that you type in the settings now counts before one that your Terminal knows.
- When the page doesn't come up, or something goes wrong on it, it says so and you can load it again. Until now the window could stay empty, and come up empty again with the same design.
- When you move several designs to another folder, they go together. If one of them can't, you hear which one before anything moves.
- **A picture that you send stands in the chat as the picture itself.** Press it and it opens large, also when you open the design again later. Until now there was only a small card, and it often stayed empty.
- An archived design that you drag a little in *Archived* stays archived. Before, it said so once more, and *Undo* brought it out.
- *Push it*: a ball, a roll or a cone comes to rest, and then your computer does, too. A thin wall no longer loses the corners that it stands on, so it doesn't fall over by itself.

**Safer**

- Whatever a design's program leaves behind in the locked box, Open Maker no longer follows a link in it that leads out. On Windows it was like that already.
- A conversation with Claude Code goes on only when its number really is one. Whatever else stands in the file of a design is left out, also when the design is from somebody else.
- Open Maker reads and writes a design only in its own folder. If a link in there leads somewhere else, it isn't followed, and that version says so. You can keep your own designs behind a link, such as on another disk.
- OpenCode and Cursor get their rules here also when you type in their command yourself.

**What we build on**

- Both apps now bring the licences of everything that is in them. [The list](THIRD_PARTY.md) says what that is, and where its source code lies.

## 0.1.4, December 2026

**New: Open Maker for Windows, as a beta**

- Download one file, open it, and Open Maker is there, with the same window as on a Mac. It brings new versions by itself.
- Windows shows a blue warning before the first start, because the file has no Microsoft signature yet. Press *More info*, then *Run anyway*.
- Every design is drawn in a locked box there, too. The box for Windows is new, and nobody outside this project has checked it. We tried it with Windows 11. [Here's what doesn't work there yet.](docs/install.md#on-windows)

**New**

- Press *Put it together* under a design in several parts. Each part moves to its place, one step after the other, with a sentence that says what to do. *What you need* lists the screws, nuts, glue and tools to buy. Your AI writes the steps when it draws the design, or when you ask.
- Press *Push it*, take the design with the mouse, and push. You see whether it slides, leans or falls, with how many grams, and what would help. Put a phone, pens or a plant on it where they have a place. It's our estimate, not a test.
- The list at the left of *My projects* shows your designs too, not only the folders. Press one to open it, or drag it to another folder. The one you opened last is marked.

**Better**

- At the bottom of *My projects*, the way to the open folder appears only where it leads somewhere, with a folder sign before each name.
- *Archived* and *Deleted* stay in sight, however long the list above them is.
- The app has a new icon. You get it with a fresh download.
- **OpenCode can't read or write your files any more** when Open Maker starts it, nor run commands, unless you have allowed that in OpenCode's own settings. Before it opens a page on the web it asks you.
- Gemini CLI isn't in the list of AIs any more, until we have tried it with the same rules.
- While Open Maker starts, you see its logo being printed.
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

**Licence:** [PolyForm Shield 1.0.0](https://polyformproject.org/licenses/shield/1.0.0). Free to use, also at work, except for a product that competes with ours. What you design is yours to sell, and the licence says so at its end. Since 0.1.5 you may also use this version under the AGPL-3.0.
