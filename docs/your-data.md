# Where your designs are stored, and when Open Maker goes online

**Your designs** are normal files in a folder called `Open Maker`, in your home folder. For each design you'll find the program, the STL, the conversation, and a STEP file if you saved one.

**A folder is a project.** Put the designs that belong together into one folder, in *My projects* or in Finder. They're real folders, and you can put folders into folders, as deep as you like.

**Add folders from anywhere,** even from an external drive: press *Add folder* in *My projects*. Nothing is copied or moved. Open Maker only writes one small hidden file into the folder, `.open-maker.json`, so that it knows it again. When you take a folder out of the list, nothing in it is deleted. When its drive isn't plugged in, it stays in the list and waits.

**Move a design to another disk,** and Open Maker copies it and compares the copy before the old one goes to the Trash, or on Windows to the Recycle Bin.

**Keep all new designs somewhere else:** choose the folder under *Settings*, *Folder*, and take your designs along if you like.

**Tell your AI once what it should always know,** for example which plastic you print with. Write it under *Settings*, *My workshop*. It's saved as `For my AI.txt` in the first folder of the list, and your AI gets it with every message.

**Your printer** is kept in Open Maker's settings. If you press *From my slicer*, Open Maker reads which printer Bambu Studio or OrcaSlicer is set to, and how large it prints. It reads that only when you press. Your AI hears which printer you chose and how large it prints, also when it comes from there. [More about choosing your printer](printers.md)

**Slicing** uses your installed slicer. It saves a sliced 3MF beside the design version to reuse the estimate. That file can include print settings and machine instructions. A printer plugin gets the prepared file when you send it.

**Automatic print settings** ask your selected AI for a recommendation. It receives the design title, version, dimensions, notes, part names, shape checks, printer, nozzle, filament types and available settings. It also receives your goal or up to 600 characters from the request that made that version here. The AI provider may charge you. Choosing a preset yourself skips this AI request. [More about slicing](printer-plugins.md)

**What you attach** goes to your AI and to nobody else. Files are copied into the design's folder. From a photo we only keep the picture, without the place, the time or the camera. A folder isn't copied. Your AI can read it for this one design, until you remove its card or close Open Maker. [Here's what it never reads.](../SECURITY.md)

**You don't need an account.** Open Maker doesn't collect any statistics, and we never see what you type or design, unless you ask us to print it.

## When Open Maker goes online by itself

- **When you install it.** It downloads Open Maker, Python and the drawing library, about 170 MB.
- **For our own designs** on the start page. They come from our website, `afterlight.engineering`, the first time you open Open Maker. After that it checks once a day whether there are new ones. They're saved on your computer, so they also open without internet. Our website sees your internet address, as every website does, but Open Maker doesn't send anything about you or your designs. You can switch off the daily check in the settings and keep the designs you have. We sign the list, and Open Maker ignores anything we haven't signed.
- **When you install a plugin.** It's downloaded from GitHub. Some plugins, such as MCP for Blender, also start a program, and only after you allowed it. You put that program on your computer yourself, or it is downloaded from PyPI, npm or its own page on GitHub. It runs with your rights, and may use the internet by itself.
- **For new versions of Open Maker.** When you open the page, and every six hours while it's open, Open Maker gets our list of versions from GitHub and compares it on your computer. If GitHub doesn't answer, it tries again after about ten minutes. When there's a newer version, it downloads that as well and tries it out in the background. That's about 3 MB, or more if one of the libraries is new. You get it when you click *Relaunch to update* or the next time you start Open Maker. GitHub sees your internet address, but nobody finds out which version you have. You can switch this off under *Settings*, *Updates*. Then nothing is checked or downloaded until you click *Check now*.
- **For a newer app, if you use the app.** It looks at the same list, a minute after it starts and then every six hours. The same switch turns that off. The app always asks before it downloads a new one, because that's a few hundred megabytes.

## Your AI

**Your AI has its own connection.** If you use your own Anthropic API key, Open Maker sends your messages to Anthropic with it. To show you which models you can choose from, Open Maker starts the AI on your computer and asks it. The AI may then check with the company behind it, but nothing you wrote is sent along.

## Having something printed

*Order a print* saves your file and opens [our website](https://afterlight.engineering/custom) in your browser. We only get what you attach and write there, and only once you send it.
