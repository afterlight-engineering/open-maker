# Open Maker for Claude

Say what you want to make, and Claude designs it for you in [Open Maker](https://open-maker.app/), ready to 3D print. You see it in 3D, change its sizes yourself, and save it as STL, 3MF or STEP.

## What you need

- **The Open Maker app,** which is free and open source, for a Mac or for Windows: [get it here](https://open-maker.app/). Open it once after installing. This plugin doesn't bring it. If it is missing, Claude tells you so.
- **[Node.js](https://nodejs.org) 18 or newer,** which starts the small file `server.mjs`.
- **Claude Code, or the Claude app on your computer,** with a paid plan. If your app still has *Cowork* beside the message, choose that: an ordinary chat of the older kind can't reach programs on your computer.
- **From your phone** it works, too, as long as the Claude app is open on the computer where Open Maker is.
- **For slicing only**, install OrcaSlicer or Bambu Studio on the same computer and choose your filament printer in Open Maker.

## Try it

- “Design a stand for my phone. It is 78 mm wide and 9 mm thick, and it should lean back a little.”
- “Make a box with a lid for 40 AA batteries, and check whether it prints without supports.”
- “Take my phone stand in Open Maker and make it 10 mm wider.”
- “Slice my saved box and lid for the Bambu Lab A1 in PLA. Keep the design unchanged and show me all the plates.”

## When you ask for a slice

Claude uses the saved design and automatic placement. If you've arranged the parts by hand or want copies, use **Prepare** in Open Maker instead. For a time and material estimate without opening a window, ask Claude to slice and just report the results.

When you ask to see the result, Claude opens **Preview** in the app or your browser. If you're busy, you can open it later from the notice. Check the layers and download the files while the review is available. The slice is temporary and leaves your last saved print file alone. Nothing is sent to a printer.

## What it does on your computer

- It starts the Open Maker that you installed, or uses the one that is open. Claude gets fifteen tools with this version of Open Maker. Twelve work with designs, plugins and the window. Three more plan a slice, run it and check how it's going. Checking a slicer's version can start it even when you only ask for a plan.
- Claude draws by writing a small program. Open Maker runs that program in a locked box, without the internet and without your files.
- Designs are kept in Open Maker's folder on your computer, each with the short sentence that Claude wrote about what it is for. Drawing and resizing add a version and keep the ones before. A new colour, a new scene or new steps take the place of the old ones.

## Your data

- **We get none of it.** There is no account. Neither the plugin nor Open Maker sends us your designs, your words or anything about your computer.
- What Claude reads with the tools goes to Anthropic as part of your conversation. That can include your design, pictures, printer model, part names, settings, estimates and warnings. The slicing tools keep the G-code on your computer.
- **The plugin** itself fetches nothing.
- **Open Maker** fetches two things by itself, from the first time that its window is open: new versions of itself from GitHub, and our starter designs from afterlight.engineering. Both can be switched off in its settings. If you add a plugin to Open Maker, that comes from GitHub, too. As with every page that you open, the other side sees your internet address.
- **Keeping and deleting:** your designs stay on your computer until you delete them.

[Our privacy policy](https://afterlight.engineering/privacy) says who we are and how to reach us: Opus Aether Private Limited, trading as Afterlight Engineering, hello@afterlight.engineering.

## If something doesn't work

- **Claude only knows `how_to_get_open_maker`:** Open Maker isn't installed, or on a Mac it was never opened. Do that, and then start a new session.
- **Claude can design but can't slice.** Update Open Maker, restart it and start a new Claude session.
- **Claude doesn't find Open Maker from your phone:** open the Claude app on your computer, leave it open, and start a new conversation.
- **The server doesn't start:** look whether `node --version` says 18 or more.
- **Anything else:** [tell us](https://github.com/afterlight-engineering/open-maker/issues/new/choose) or write to hello@afterlight.engineering. For a security hole, please follow [SECURITY.md](https://github.com/afterlight-engineering/open-maker/blob/main/SECURITY.md) and don't open an issue.

Open Maker comes from [Afterlight Engineering](https://afterlight.engineering). It works with Claude, and isn't made or checked by Anthropic. Licence: AGPL-3.0.
