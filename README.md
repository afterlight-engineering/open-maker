<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/banner-night.webp">
    <img src="docs/brand/banner-day.webp" width="100%" alt="Open Maker by Afterlight Engineering. A desk lamp shines on seven designs that came out of it: a marble run, a cactus, a palace, a house on a rock, a clock tower, a brush holder and a stepwell">
  </picture>
</p>

<h1 align="center">Design real things with your own AI</h1>

<p align="center">A free alternative to Claude's 3D Builds. It runs on your own computer, with the AI you already use.</p>

<p align="center">
  <a href="#install"><b>Install</b></a> ·
  <a href="#which-ai">Which AI</a> ·
  <a href="#plugins">Plugins</a> ·
  <a href="docs/questions.md">Questions</a> ·
  <a href="#get-help-or-help-out">Help build it</a> ·
  <a href="https://x.com/openmakerapp">X</a>
</p>

<p align="center">
  <a href="https://github.com/afterlight-engineering/open-maker/releases"><img src="https://img.shields.io/github/v/release/afterlight-engineering/open-maker?include_prereleases&label=version&color=153a29" alt="Version"></a>
  <a href="https://github.com/afterlight-engineering/open-maker/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/afterlight-engineering/open-maker/ci.yml?branch=main&label=tests" alt="Tests"></a>
  <a href="LICENSE.md"><img src="https://img.shields.io/badge/licence-PolyForm%20Shield-153a29" alt="Licence: PolyForm Shield 1.0.0"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/window-night.webp">
    <img src="docs/window-day.webp" width="100%" alt="A desk lamp with a jointed arm in the middle. At the left its sizes, the list of its nine parts and the sliders that bend the arm, at the right the conversation with the AI">
  </picture>
</p>

Describe something you need, like "a stand for my phone that also holds a pen". Your AI designs it and you see it in 3D. Pull a few sliders, tap a spot and ask for a change, and when you're happy with it, print it.

Open Maker is text to CAD, for single objects and for things with several parts. You get STL and 3MF files for 3D printing, and STEP files for a workshop. It's free, and the code is open. It's also an early alpha, so expect some rough edges. The next version is only days away.

3D printing is just the beginning. [This is where we want to take it.](#where-this-is-going)

## Install

**Open Maker works on Macs today. On Windows it runs from its source, as a first try.** On a Mac there are three ways to get it. You get the same Open Maker each time, with the same designs, and it always runs on your own computer.

**In your browser, without an app.** Paste this into the Terminal. It installs Open Maker, starts it as a small server that only your Mac can reach, and opens it in your browser:

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/releases/latest/download/install.sh | sh
```

**With npm,** if you have Node.js. This does the same, and you can use it every time you want to start Open Maker:

```sh
npx open-maker
```

**As a Mac app,** in a window of its own. [Download it here](https://github.com/afterlight-engineering/open-maker/releases/latest). You need a Mac with Apple silicon and macOS 13 or newer, and you have to [allow it once in System Settings](docs/install.md#as-an-app), because we don't pay for Apple's signature yet.

You'll need macOS 12 or newer, 2 GB of free space, and an AI on your computer, such as Claude Code. [How to update or remove Open Maker](docs/install.md)

**On Windows 10 or 11** there is no installer yet. With [uv](https://docs.astral.sh/uv) on your computer, get the code and start `start.cmd` in its folder. It was tried on one computer with Windows 11, and some things only work on a Mac so far: [what to expect on Windows](docs/install.md#on-windows-from-the-source)

No AI yet? Open any design on the start page and play with its sliders. That works without one.

## Six designs, and what we typed

<table>
  <tr>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/marble-run.png" alt="A tower with a track winding down into a cup"><br>“A marble run: a round tower with a track that winds down around it into a cup”</td>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/palace.png" alt="A small palace with an onion dome and pierced windows"><br>“A little palace with carved jali windows, for an LED tea light”</td>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/house-on-a-rock.png" alt="A house with a balcony on a rock, with stairs around it"><br>“A planter like a tiny house on a rock, with winding stairs, windows and a balcony”</td>
  </tr>
  <tr>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/cactus.png" alt="A cactus with two arms and holes for pens, in a six-sided pot"><br>“A pen holder like a little cactus, for four pens”<br>then a slider, a tap on the pot, and<br>“Make this six-sided”</td>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/stepwell.png" alt="A square box with terraces and small stairs going down inside"><br>“A desk organiser like an old Indian stepwell, with stairs going down to the pens”</td>
    <td width="33%" align="center" valign="top"><img src="docs/gallery/phone-and-pen.png" alt="A stand for a phone with a tube for a pen beside it"><br>“A stand for my phone that also holds a pen”<br>and three sizes that the AI asked for</td>
  </tr>
</table>

Claude Code drew each of these in under three minutes, using Opus 5.6. For the palace and the house, Open Maker's print check noticed something hanging in mid-air. We clicked once to have the AI fix it, which took another minute and a half. We haven't printed any of the six yet. And please only ever put an LED light in the palace, never a real flame.

## It can handle several parts, too

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/parts-night.webp">
  <img src="docs/parts-day.webp" width="100%" alt="A desk lamp like a small robot arm, with the list of its nine parts, and beside it the same lamp pulled apart">
</picture>

“A desk lamp like a friendly little robot arm: a heavy foot, two arms and a shade that takes a round USB LED light. The joints stay where I put them, with thumb screws.”

That was our first message. Claude Code asked how wide and thick the light is and how big its plug is, then drew the lamp in nine parts. We asked for three changes:

- “It must not tip over when I stretch it out all the way, with sand in the foot and a light of 100 g. And add clips on both arms that hold the cable.”
- “Make the shade rounder, like a bell. And the lower arm should stop before the light can hit the foot.”
- “When I make both arms 90 mm long, it can't be drawn any more. Please mend that.”

The AI needed twelve minutes in total, with Opus 5.6, and we didn't change anything by hand. In Open Maker you can bend every joint with a slider, hide any part, and pull the whole lamp apart to see how it goes together. You'd buy the light, the screws and the nuts yourself, and fill the foot with sand.

**We haven't printed the lamp yet,** so this is what we know on paper. By our own calculation it has a safety margin of 1.8 against tipping over, even when it's stretched out all the way. The print check still finds half a square centimetre of the shade that has nothing under it.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/how-it-works-night.svg">
  <img src="docs/how-it-works.svg" width="100%" alt="You say it, your AI writes a small program, your computer draws it, you change it and get it made">
</picture>

1. **You say what you want.** Add the sizes if you know them. You can also attach photos, a PDF, a 3D file or a whole folder.
2. **Your AI writes a small program that draws it.** It looks at the result and tries again if something is wrong.
3. **Your computer runs that program in a locked box,** with no internet and no access to your files.
4. **You change what you like.** Move the sliders, or tap a spot and say what should be different.

A design can have up to twelve parts, and Open Maker checks whether they fit together. It can also be something that comes off the printer in one piece and already moves, like a lid on a hinge. In that case Open Maker checks that there's enough of a gap for it to move.

## Which AI

Open Maker works with an AI you already have. Your messages go straight from your computer to the company behind that AI, and you pay their normal price. We don't charge anything on top.

| | Have we tried it? |
| --- | --- |
| Claude Code and Codex, signed in with your own account | Yes |
| Cursor and OpenCode, with the model you choose | Yes |
| Copilot CLI, Qwen Code, Gemini CLI | Not yet, but they should work |
| Your own Anthropic API key | It's built in, but we haven't tried it with a real key yet |

An account for a chat website isn't enough on its own. [Here's more about each option.](docs/ais.md)

Would you rather stay in Codex, Cursor or Claude Desktop? [Connect it to Open Maker](docs/connect.md), then ask it there: *"Design me a stand for my phone, in Open Maker"*.

## Get it made

**Print it yourself.** Download the STL or 3MF file and print it on your own 3D printer. If a workshop is going to mill or cut it, give them the STEP file.

**Or we print it for you.** Press *Have it printed*. Open Maker saves your file and opens [our website](https://afterlight.engineering/custom), where you attach it. One of us emails you a price, and if you say yes, we print it and [send it to you](https://afterlight.engineering/shipping).

## What it can't do yet

- It only works on Macs, and we've only tried it on ones with Apple silicon.
- A design has at most twelve parts, and each part has one colour.
- It can't tell you how much weight something will hold, and it doesn't check for walls that are too thin.

[Everything it can't do yet](docs/limits.md) · [Where your designs are stored, and when Open Maker goes online](docs/your-data.md) · [How the locked box protects you](SECURITY.md)

## Plugins

Plugins teach your AI new skills or add a button to Open Maker. The *Plugins* page has a list to choose from. It tells you which ones were made by other people, and whether one of us has checked them. You can also add any plugin by its GitHub address.

They use the same format as plugins for Claude Code and Codex. A plugin's programs run outside the locked box, so take a look at it before you allow them.

## Where this is going

We want Open Maker to take you from a first idea to a finished product, however complex it is and however it gets made. 3D printing is where we're starting.

| | Works today | We're working on | Where we're heading |
| --- | --- | --- | --- |
| **What you can design** | Single objects, and several parts that fit together, come apart and move | | Whole products, with electronics and motors |
| **How you can make it** | 3D printing in real filament colours, and a STEP file for other workshops | More printers | Laser cutting, sheet metal, CNC milling, moulding |
| **What you can check first** | A first look at whether it will print, whether the parts fit, and whether it tips over | How much it can carry | Movement, heat, and the best way to make it |

Only the first column works today. The rest is what we're aiming for, and you can help us get there with [a plugin](#plugins) or [some code](CONTRIBUTING.md).

We're also planning an installer for Windows, more designs to start from, and access to Afterlight Studio's AI, paid with credits, for people who don't have an AI of their own.

## How is it different from Claude's 3D Builds?

3D Builds is part of Claude. You can use it on your phone too, and it can estimate the stress on a design. Open Maker runs on your own computer, works with the AI you choose, and lets you read and change its code. Both can design things with several parts, but Open Maker doesn't estimate stress yet. Anthropic didn't make Open Maker and doesn't endorse it. [More questions and answers](docs/questions.md)

## Get help, or help out

- **Have a question or an idea, or made something you like?** Tell us in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions).
- **Did something break or come out strange?** [Open an issue](https://github.com/afterlight-engineering/open-maker/issues/new/choose) and add the design's program.
- **Found a way out of the locked box?** Please [email us](SECURITY.md) and don't open a public issue.
- **Want to build it with us?** You can add a starter design, an AI or a plugin in an afternoon. [CONTRIBUTING.md](CONTRIBUTING.md) shows you how.

## Who makes it

We're Afterlight Engineering, a company in Bengaluru, India. We make personalised products with our AI and 3D print them ourselves.

[afterlight.engineering](https://afterlight.engineering) · [hello@afterlight.engineering](mailto:hello@afterlight.engineering) · X: [@openmakerapp](https://x.com/openmakerapp) and [@afterlighteng](https://x.com/afterlighteng) · [YouTube](https://www.youtube.com/@openmakerapp) · [LinkedIn](https://www.linkedin.com/company/afterlight-engineering)

## Licence

- **Your designs are yours.** You can sell them, as files or as finished things, even if you started from one of ours. The last part of the licence says so.
- **Open Maker is free to use** at home, at school and at work. You can read the code, change it and share it under the same licence.
- **You can't turn it into a product that competes with ours.** That's why we say the code is open, but we don't call it open source.
- **Want to offer it as a product, or build it into your own shop?** [Talk to us.](https://afterlight.engineering/contact)

The exact words are in [LICENSE.md](LICENSE.md). The names Open Maker and Afterlight Engineering and our sun logo belong to us, so please give your own version a different name and logo.

<sub>Claude Code belongs to Anthropic, and the other AIs belong to the companies that make them. None of them made or endorsed Open Maker. Here's [everything we build on](THIRD_PARTY.md).</sub>
