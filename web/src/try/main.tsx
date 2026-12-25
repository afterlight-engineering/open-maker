import "@fontsource-variable/space-grotesk/wght.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Guard } from "../Guard";
import { Hints } from "../hints/Hints";
import "../sizes.css";
import "../look.css";
import "../open-maker.css";
import "../shell/shell.css";
import "../components/adjust.css";
import "../viewer/tools.css";
import "../start/start.css";
import "../themes/themes.css";
import "../small.css";
import "./try.css";
import { watchTheComputer } from "../start/look";
import { App } from "./App";

watchTheComputer();

// try/old.js has said that this browser is too old.
if (!("old" in document.documentElement.dataset)) createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Guard>
      <App />
      <Hints />
    </Guard>
  </StrictMode>,
);
