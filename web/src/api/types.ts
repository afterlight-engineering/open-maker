import type { Edit } from "../byhand/edits";
import type { PartOfDesign } from "../parts/pose";
import type { Feature } from "../viewer/features";

import type { Card, Takes } from "../bring/api";

/** What the server says. `open_maker/server.py` is the other side of it. */

export interface Mesh {
  vertices: number[];
  indices: number[];
  /** Whose these triangles are, one part after the other. Empty when the design is in one. */
  parts?: PartOfDesign[];
}

export interface Size {
  value: number;
  min: number;
  max: number;
  step: number;
  label: string;
}

export interface Version {
  design: string;
  number: number;
  why: string;
  made_at: string;
  size_mm: number[];
  notes: string[];
  sizes: Record<string, number>;
  schema: Record<string, Size>;
  code: string;
  /** This Open Maker wrote its program, so it may be drawn again. */
  ours: boolean;
  /** What was changed by hand after its program: how large all of it is. It is in the mesh already. */
  edits?: Edit[] | undefined;
  mesh: Mesh;
}

export interface Design {
  id: string;
  title: string;
  made_at: string;
  shown: number;
  versions: { number: number; why: string; made_at: string }[];
  /** What it is shown in, once somebody chose it. It changes nothing in the shape. */
  filament?: Filament | undefined;
  /** The parts that have one of their own, by name. */
  dressed?: Record<string, Filament> | undefined;
  /** What was changed by hand and not saved, by the number of the version that it was changed on. */
  unsaved?: Record<string, Change>;
}

/** What differs from a version: its sizes, how large all of it is, and the joints by the names of their parts, in degrees. */
export interface Change {
  sizes: Record<string, number>;
  bent: Record<string, number>;
  /** Only when all of it is larger or smaller than the version. */
  edits?: Edit[] | undefined;
}

/** A real filament, or one of our own eight colours: then it has no maker and no `id`. */
export interface Filament {
  /** Restore this preset only if it is still offered for the selected printer. */
  profile?: string;
  id: string;
  maker: string;
  /** What the maker calls it, such as “PLA Matte”. */
  line: string;
  name: string;
  /** Several when it changes its colour. */
  hexes: string[];
  finish: "" | "matte" | "silk" | "glossy" | "clear" | "glitter" | "marble" | "glow";
  material: string;
  /** In °C, from and to, or one number. */
  nozzle?: number[];
  bed?: number[];
  density?: number;
}

export interface PrinterAppearance {
  frame?: "gantry" | "cantilever" | "enclosed";
  body?: string;
  accent?: string;
}

export interface PrinterPreview {
  /** How wide, deep and high it prints, in mm. */
  size: number[];
  enclosed?: boolean;
  appearance?: PrinterAppearance;
}

export interface Printer extends PrinterPreview {
  /** Maker and name, as on our list. Empty when it isn’t on it: then only its sizes are known. */
  name: string;
  kind: "filament" | "resin";
  slicer?: string;
}

/** One on our list, with its maker’s page that this is from. */
export type ListedPrinter = Printer & {
  from?: string;
  maker?: string;
  cover?: boolean;
  nozzles?: number[];
  /** For these beds size is the printable square inside the bed. */
  bed?: "round" | "polygon";
  unavailable?: boolean;
  reason?: string;
};

/** One from the list, one by its size, or none: for a design that means the one for all designs again. */
export type PrinterWanted = { name: string } | Printer | { size: number[] } | { none: true };

export interface FoundInSlicers {
  found: (Printer & { slicer: string })[];
  /** Where it looked. */
  looked: string[];
}

export interface Filaments {
  on: boolean;
  makers: { name: string; lines: { line: string; colours: number; material?: string }[] }[];
  mine: Filament[];
  sources: { name: string; by: string; link: string }[];
}

export interface FoundFilaments {
  groups: { maker: string; line: string; colours: Filament[] }[];
  /** So many more would fit. */
  more: number;
  /** They fit with every word. Otherwise they are the nearest. */
  exact: boolean;
}

export interface DesignInList {
  id: string;
  title: string;
  versions: number;
  /** The one that is looked at. */
  shown: number;
  /** An AI is working on it. */
  busy: boolean;
  changed_at: string;
  /** The first colour of its filament. Without it, it keeps the one that this browser remembers. */
  colour?: string;
  /** The same for the parts that have their own. */
  dressed?: Record<string, string>;
  /** The folder it lies in: in which root, and the way to it in there. */
  root: string;
  path: string;
  /** Put away: neither under Recent nor in the list, until somebody brings it back. */
  archived: boolean;
  /** The version that is looked at, in all. */
  size_mm: [number, number, number] | null;
}

/** A folder that stands in the list by itself: the first one, or one that somebody added. */
export interface Root {
  id: string;
  name: string;
  /** As a person reads it: `~/Desktop/Client work`. */
  shown: string;
  /** It isn't, when its drive is not plugged in. */
  there: boolean;
}

export interface FolderHere {
  name: string;
  path: string;
  /** There are folders in it. */
  more: boolean;
}

/** Everything in all folders, the newest first. */
export interface AllDesigns {
  designs: DesignInList[];
  roots: Root[];
  /** A large folder is still being looked through. What was found so far is there. */
  reading: boolean;
  /** How many deleted ones there are to bring back. */
  deleted_ones: number;
}

export interface Deleted {
  key: string;
  design: string;
  title: string;
  at: string;
  /** “Open Maker / Gifts” */
  from: string;
  bytes: number;
}

export interface Line {
  says: string;
  status: "now" | "done" | "failed";
  /** Only of a line about the web: the addresses that a search brought back, or the one that was opened. */
  links?: string[];
  /** What the AI wants to know from the page that was opened. */
  asks?: string;
}

export interface Question {
  question: string;
  unit?: string;
  suggestion?: string;
  why?: string;
}

export interface Said {
  who: "you" | "ai";
  text: string;
  /** The name of the model that answered, where there are several. */
  model?: string;
  /** Another model than the chosen one answered, and why. */
  note?: string;
  /** So many did it take, where credits are counted. What is left is what there was without the sum of these. */
  credits?: number;
  /** Another one goes on from here, and why. It stands below the finished design. */
  after?: string;
  /** What went along with it. */
  files?: Card[];
  lines?: Line[];
  versions?: number[];
  questions?: Question[];
  /** What the person might want after this, as they would say it. */
  next?: string[];
  seconds?: number;
  trouble?: string;
  /** When it was kept, so for an answer the end of the turn. What the page hears while it happens has none yet. */
  at?: string;
}

export interface WholeDesign {
  design: Design;
  version: Version | null;
  talk: Said[];
  /** An AI is working on it, and maybe asks for a permission. */
  busy: boolean;
  /** The one at work is an agent from outside, such as Claude in its own window. */
  visitor?: boolean | undefined;
  permission: Permission | null;
}

export interface CheckRow {
  id: string;
  label: string;
  status: "good" | "look";
  says: string;
}

/**
 * What the computer says about an AI right now. `missing` is not here, `untested` is here and has drawn nothing yet, `ready` has drawn
 * something, `failed` went wrong the last time. `elsewhere` and `soon` can't be chosen.
 */
export type AIState = "missing" | "no_key" | "signed_out" | "untested" | "testing" | "ready" | "failed" | "elsewhere" | "soon";

/** As its makers name it. The one without an id is the one that works when none is chosen. */
export interface Model {
  id: string;
  name: string;
  about: string;
  older: boolean;
  thinking: string[];
  /** Who made it, where those of several makers are offered. */
  maker?: string;
  /** What kind of designs it is good for, in a sentence for whoever has chosen it. */
  good_for?: string;
  /** One word beside its name, such as "Open". */
  sign?: string;
  /** So many credits does a design usually take, where credits are counted. Of the row that chooses by itself: the most. */
  takes?: number;
  /** The kind of models it belongs to, by its name in what is left. */
  pot?: string;
}

/** What is left of the free use, from 0 to 1. Where credits are counted, how many for each kind of models, and for which models there are none. */
export interface Left {
  share: number;
  pots?: { name: string; left: number; of: number }[];
  over?: string[];
  paid?: string[];
  /** Those that nobody can use now, however much somebody has left, and when they are back: "back tomorrow", or "" when nobody knows. */
  away?: Record<string, string>;
  /** Nobody can begin any more today, however much is left for them. In a sentence. */
  full?: string;
}

export interface AboutAI {
  id: string;
  name: string;
  chosen: boolean;
  state: AIState;
  says: string;
  /** One of us has made designs with it. */
  tried?: boolean;
  /** It can look things up on the web here. */
  looks_up?: boolean;
  /** Its own, when its makers agreed to that: a picture as an address of its own. */
  logo?: string;
  /** The page that says how to get it. */
  get?: string;
  /** What to type in the Terminal to sign in. */
  sign_in?: string;
  /** It can also open the browser for that by itself. */
  signs_in?: boolean;
  /** The first two numbers of its own version. */
  version?: string;
  /** When it last drew something here. */
  worked_at?: string | null;
  /** It was asked for its models, and hasn't answered yet. */
  asking?: boolean;
  model?: string;
  /** How hard it thinks. "" is as its makers set it. */
  thinking?: string;
  models?: Model[];
  command?: string;
  can_forget?: boolean;
  /** The base URL of an OpenAI-compatible API. */
  base?: string;
  /** Ours: on a server, or Open Maker in the app, where one signs in to it. */
  included?: boolean;
}

/** How far somebody is with signing in to Open Maker. The pass itself never comes to the page. */
export interface SigningIn {
  signed_in: boolean;
  /** Waiting for an email code or for their browser to come back. */
  waits: boolean;
  trouble: string;
  /** `false`: this computer has no safe place for the pass, so it's kept until Open Maker is closed. */
  lasts: boolean;
  /** Where the browser was sent, and whether that worked. Only right after it began. */
  address?: string;
  opened?: boolean;
}

export interface PluginJob {
  kind: "install" | "update" | "remove";
  state: "waiting" | "fetching" | "comparing" | "removing" | "failed";
  done: number;
  of: number;
  /** Why it failed. */
  says: string;
}

/** A program of other makers that Open Maker can install: a slicer, an AI, or what plugins run on. */
export interface Program {
  id: string;
  name: string;
  kind: "slicer" | "ai" | "runtime";
  /** Its makers' page. */
  page: string;
  /** What one gets. An AI always comes in its newest version, and nobody knows its size before. */
  version: string | null;
  size: number | null;
  /** It is on this computer, whoever put it there. */
  here: boolean;
  /** The version that Open Maker put there. */
  ours: string | null;
  job: { kind: "install" | "update" | "remove" | "sign-in"; state: "waiting" | "fetching" | "comparing" | "unpacking" | "starting" | "installing" | "signing-in" | "removing" | "failed"; done: number; of: number; says: string } | null;
}

export interface Plugin {
  name: string;
  title: string;
  /** The colours that it brings for the page. */
  theme?: unknown;
  /** What it belongs to, when it says so. One with "theme" brings colours. */
  kind: string;
  description: string;
  /** Which drawing stands beside it (shell/signs.tsx). Only from our list. */
  sign: string;
  /** What was different when the same wish was drawn with it and without it. Empty: it is knowledge for the AI, and nothing more. */
  tried: string;
  /** What it is, in two or three sentences for people, and one thing to ask for with it. Only from our list. */
  says: string;
  wish: string;
  /** On GitHub, on the day that our list was written. */
  stars: number | null;
  /** What to install before its program can start, step by step. What stands between ` is typed or copied. */
  needs: string[];
  /** Words that call for it, when somebody types them. A # stands for any number. Only from our list. */
  when: string[];
  /** It works only where Open Maker runs on a computer of one's own. */
  needs_a_computer: boolean;
  /** What stands in its pages, and what one should know before using it. Only from our list. */
  teaches: string;
  note: string;
  version: string;
  by: string;
  license: string;
  from: string;
  /** Its folder on GitHub, at this commit. */
  link: string;
  commit: string | null;
  mark: "made" | "checked" | "not_checked";
  mark_says: string;
  /** On our list. The others came from an address that somebody typed. */
  listed: boolean;
  /** A part of Open Maker with a switch, and nothing to install or to remove. */
  built_in: boolean;
  from_the_start: boolean;
  /** Its files came with Open Maker. */
  comes_along: boolean;
  installed: boolean;
  /** Installed and not switched off. */
  on: boolean;
  /** Our list names another version than the one that is installed. */
  newer: boolean;
  pages: string[];
  /** In all its pages together. */
  words: number | null;
  programs: { name: string; starts: string }[];
  programs_allowed: boolean;
  /** Which of Node.js and uv its programs start with, by their ids in the list of programs to install. */
  runs_on?: string[];
  fills?: "slicer" | "printer";
  /** What goes on with it at the moment. The server knows, so each window shows the same. */
  job: PluginJob | null;
}

export type Facing = "top" | "bottom" | "left" | "right" | "front" | "back" | "mixed";

export interface Limits {
  facings: Partial<Record<Facing, string>>;
}

/** One version of a design, while a phone on the same Wi-Fi may open it. `code` is a picture of `address`, to scan. */
export interface OnPhone {
  address: string;
  code: string;
  number: number;
  minutes: number;
}

export interface Update {
  /** It was put here by its installer, which can also bring a newer version. */
  possible: boolean;
  /** It may look for one and bring it by itself. */
  on: boolean;
  version: string | null;
  what: string[];
  /** The one that they went back from. It isn't offered again. */
  passed: string | null;
  /** When it looked last, in seconds since 1970, and why it couldn't. */
  looked: { at: number; trouble: string } | null;
  looking: boolean;
  /** `ready`: it is in place, and the next start takes it. `failed`: it did not work here so far, and `says` why. `new-app`: on Windows, it needs a new app, which one gets by hand. */
  state: "" | "working" | "ready" | "failed" | "new-app" | "relaunching";
  says: string;
}

/** The folder of all designs. */
export interface Kept {
  /** As a person reads it: `~/Open Maker`. */
  folder: string;
  /** It isn't, when its drive is not plugged in. */
  there: boolean;
  count: number;
  moving: { done: number; of: number } | null;
  /** What happened since the last start, for example that a move was cut off. */
  note: string | null;
}

/** What would happen with another folder. */
export interface FolderPlan {
  folder: string;
  shown: string;
  from: string;
  /** How many designs would go there, and how many are there already. */
  here: number;
  there: number;
}

/** What agents outside did, such as Claude in its own window (`open_maker/outside.py`). */
export interface Outside {
  at: number;
  changed: string[];
  /** One has finished, and its design should be shown. */
  wish: { number: number; design: string; title: string; by: string; review?: string } | null;
}

export interface Health extends Limits {
  version: string;
  /** Where the source code of exactly this version lies. Settings, About shows it. */
  source: string;
  draws: boolean;
  why_not: string | null;
  designs_folder: string;
  designs: Kept;
  /** What every AI should always know, in the person’s own words. */
  knows: string;
  knows_chars: number;
  ais: AboutAI[];
  message_chars: number;
  takes: Takes;
  /** Where “Order a print” leads; without it there is no such button. */
  print_page: string | null;
  update: Update;
  /** The plugin “Filament colours” is switched on. */
  filaments?: boolean;
  /** The one for all designs, once somebody has chosen it. */
  printer?: Printer | null;
  /** The designs that are for another one, by their ids. */
  own_printers?: Record<string, Printer>;
  /** A plugin is being fetched or removed. */
  plugins_busy?: boolean;
  /** For each plugin on our list that isn't on: the words that call for it. */
  plugins_when?: Record<string, string[]>;
  examples: OurDesign[];
  /** Our designs come from our server when the page is opened for the first time. */
  examples_state: "here" | "coming" | "missing";
  /** It looks for new ones of ours each day. */
  examples_on: boolean;
  /** Open Maker runs on a server, and its AI is included (`open_maker/hosted.py`). The next three are only there then. */
  hosted?: boolean;
  /** A key of one's own may be used instead. */
  own_key?: boolean;
  /** How much of the free use is left, from 0 to 1. Missing when nobody has said it, and with a key of one's own. */
  left?: Left;
  /** Where the account is on our website, and in the app (`me`) where the page asks who is signed in. */
  account?: { out: string; me?: string; session?: string };
  /** Where the page asks, once, for what somebody typed before they signed in. */
  typed?: string;
  /** An AI that can may look things up on the web. Missing on a server where none can (`open_maker/hosted.py`): then there is no switch for it. */
  looks_up?: boolean;
}

/** One of our own to begin with, and its pictures: by day, by night, and its shadow alone. */
export interface OurDesign {
  name: string;
  title: string;
  /** The name of the colour that it opens in. */
  colour: string;
  pictures: Record<"day" | "night" | "shade", string>;
}

export interface Permission {
  id: string;
  wants: string;
  /** A sentence of Open Maker's own to put before it, when it is not the agent that asks. */
  why?: string;
  options: { id: string; says: string; kind: "allow_once" | "allow_always" | "reject_once" | "reject_always" }[];
}

/** The shape as the 3D view takes it. */
export interface BuiltRevision {
  kind: string;
  revision: string;
  mesh: Mesh;
  of?: Version;
}

/** A spot on the shown version, in the program's own millimetres. */
export interface AreaSelection {
  revision: string;
  version: number;
  min: number[];
  max: number[];
  facing: Facing;
  image: string;
  /** The edge, the hole or the face that was pressed. Without it a box was drawn. */
  what?: { kind: "edge" | "hole" | "face"; says: string; detail: string };
  feature?: Feature;
}
