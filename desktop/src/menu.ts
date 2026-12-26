import { Menu, type MenuItemConstructorOptions } from "electron";

/** What a menu asks of the page. The page hears it as an event, see `web/src/shell/Window.tsx`. */
export type Asked = "new" | "designs" | "settings" | "list" | "updates" | "relaunch";

interface Acts {
  page: (asked: Asked) => void;
  reload: () => void;
  folder: () => void;
  log: () => void;
  newApp: () => void;
  zoom: (by: number) => void;
}

export interface News {
  /** The number of a new version that only waits for a new start. */
  ready: string | null;
  /** One is being fetched. */
  coming: boolean;
  /** So much of a new app is here, of 100, while it is fetched. */
  app: number | null;
}

export function setMenu({ page, reload, folder, log, newApp, zoom }: Acts, mac: boolean, { ready, coming, app }: News) {
  const line: MenuItemConstructorOptions = { type: "separator" };
  const settings: MenuItemConstructorOptions = { label: "Settings…", accelerator: "CmdOrCtrl+,", click: () => page("settings") };
  const update: MenuItemConstructorOptions = ready
    ? { label: `Restart to update to Open Maker ${ready}`, click: () => page("relaunch") }
    : coming
      ? { label: "Downloading a new version…", enabled: false }
      : { label: "Check for updates…", click: () => page("updates") };
  const window: MenuItemConstructorOptions =
    app === null ? { label: "Look for a new app…", click: newApp } : { label: app < 100 ? `Downloading the new app… ${app}%` : "Trying the new app…", enabled: false };
  const template: MenuItemConstructorOptions[] = [
    ...(mac ? [{ role: "appMenu", submenu: [{ role: "about" }, line, settings, update, line, { role: "hide" }, { role: "hideOthers" }, { role: "unhide" }, line, { role: "quit" }] } satisfies MenuItemConstructorOptions] : []),
    {
      label: "File",
      submenu: [
        { label: "New design", accelerator: "CmdOrCtrl+N", click: () => page("new") },
        { label: "My projects", accelerator: "CmdOrCtrl+Shift+D", click: () => page("designs") },
        { label: mac ? "Show the folder in Finder" : process.platform === "win32" ? "Show the folder in Explorer" : "Show the folder", click: folder },
        line,
        ...(mac ? [{ role: "close" } as const] : [settings, line, { role: "quit" } as const]),
      ],
    },
    { role: "editMenu" },
    {
      label: "View",
      submenu: [
        { label: "Show or fold the list", accelerator: "CmdOrCtrl+B", click: () => page("list") },
        line,
        { label: "Zoom in", accelerator: "CmdOrCtrl+Plus", click: () => zoom(0.5) },
        { label: "Zoom in", accelerator: "CmdOrCtrl+=", click: () => zoom(0.5), visible: false, acceleratorWorksWhenHidden: true }, // the same key, without Shift
        { label: "Zoom out", accelerator: "CmdOrCtrl+-", click: () => zoom(-0.5) },
        { label: "Actual size", accelerator: "CmdOrCtrl+0", click: () => zoom(0) },
        line,
        { label: "Load the page again", accelerator: "CmdOrCtrl+R", click: reload },
        { role: "togglefullscreen" },
      ],
    },
    { role: "windowMenu" },
    // Only a Mac brings a new window by itself. Elsewhere one gets it by hand.
    { role: "help", submenu: [mac ? window : { label: "Get the newest version…", click: newApp }, { label: "Show the log", click: log }] },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}
