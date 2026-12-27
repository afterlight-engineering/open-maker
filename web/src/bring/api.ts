import { api, ask } from "../api/client";
import type { Plugin } from "../api/types";
import { below } from "../lib/below";

export type Kind = "picture" | "text" | "pdf" | "model" | "design" | "folder" | "other";

/** Something that somebody brought, as the server describes it. `open_maker/brought.py` is the other side of this. */
export interface Card {
  id: string;
  name: string;
  kind: Kind;
  /** In a few words: "PDF, 4 pages". */
  says: string;
  /** Why the AI can't read it, in a sentence. */
  trouble: string;
  /** There is a picture of it. */
  picture: boolean;
  /** Of a photo: how wide and how high it is. */
  sides?: [number, number];
}

/** What it takes. All limits stand on the server. */
export interface Takes {
  files: number;
  bytes: Record<string, number>;
  /** Of an ending. Any other one is "other". */
  kinds: Record<string, Kind>;
  /** Whether a folder can be added on this computer. */
  folder: boolean;
}

export const bring = {
  file: (file: File) => ask<{ file: Card }>("/api/files", new Blob([file]), null, { "X-File-Name": encodeURIComponent(file.name) }),
  /** Opens the Mac's own window. `null` when somebody closed it without choosing. */
  folder: () => ask<{ file: Card | null }>("/api/files/folder", {}),
  design: async (design: string) => ask<{ file: Card }>("/api/files/design", { design, ...(await api.settle(design)) }),
  remove: (id: string) => ask<object>("/api/files/remove", { id }),
  /** Those of a design, among them the folders that its AI may look into. */
  of: (design: string) => ask<{ files: Card[] }>(`/api/designs/${design}/files`),
  /** Those that were added and not sent yet. */
  here: () => ask<{ files: Card[] }>("/api/files"),
  plugins: () => ask<{ plugins: Plugin[] }>("/api/plugins"),
  plugin: (name: string, yes: boolean) => ask<{ plugins: Plugin[] }>("/api/plugins/switch", { name, yes }),
};

/** The address of its picture, before and after its message was sent. */
export const pictureOf = (card: Card, design: string | null) => (card.picture ? below(`/api/${design ? `designs/${design}/` : ""}files/${card.id}/picture`) : null);
