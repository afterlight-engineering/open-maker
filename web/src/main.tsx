import "@fontsource-variable/space-grotesk/wght.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./sizes.css";
import "./open-maker.css";
import "./components/adjust.css";
import "./viewer/tools.css";
import "./start/start.css";
import "./start/calm.css";
import "./start/dark.css";
import "./start/eye.css";
import "./atwork/atwork.css";
import "./themes/themes.css";
import { watchTheComputer } from "./start/look";

watchTheComputer();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
