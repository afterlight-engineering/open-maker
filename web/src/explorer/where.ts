import type { Root } from "../api/types";

/** Where a folder lies, or a design: in which root, and the way to it in there. "" is the root itself. */
export interface Where {
  root: string;
  path: string;
}

/** The folder that is always there. */
export const FIRST: Where = { root: "first", path: "" };

/** Two places in the list at the left that are no folders. */
export const ARCHIVED: Where = { root: "archived", path: "" };
export const DELETED: Where = { root: "deleted", path: "" };
const NAMES: Record<string, string> = { [ARCHIVED.root]: "Archived", [DELETED.root]: "Deleted" };
export const isFolder = ({ root }: Where) => !(root in NAMES);

export const keyOf = ({ root, path }: Where) => `${root}/${path}`;
export const whereOf = (key: string): Where => ({ root: key.slice(0, key.indexOf("/")), path: key.slice(key.indexOf("/") + 1) });
export const same = (a: Where, b: Where) => a.root === b.root && a.path === b.path;

/** It lies in this folder, however deep, or is this folder. */
export const within = (one: Where, folder: Where) => one.root === folder.root && (folder.path === "" || one.path === folder.path || one.path.startsWith(`${folder.path}/`));

/** All folders on the way to it: the root first, and itself last. */
export const way = ({ root, path }: Where): Where[] => {
  const names = path ? path.split("/") : [];
  return ["", ...names].map((_, at) => ({ root, path: names.slice(0, at).join("/") }));
};

export const nameOf = ({ root, path }: Where, roots: Root[]) => path.split("/").at(-1) || (roots.find((one) => one.id === root)?.name ?? NAMES[root] ?? "");

/** "Open Maker / Gifts" */
export const wayOf = (where: Where, roots: Root[]) => way(where).map((one) => nameOf(one, roots)).join(" / ");
