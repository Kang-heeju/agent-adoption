import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-kr/400.css";
import "@fontsource/ibm-plex-sans-kr/500.css";
import "@fontsource/ibm-plex-sans-kr/600.css";
import "@fontsource/hahmlet/600.css";
import { App } from "./App";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/controls.css";
import "./styles/report.css";
import "./styles/detail.css";
import "./styles/funnel.css";
import "./styles/facts.css";
import "./styles/meters.css";
import "./styles/diagnosis.css";
import "./styles/measures.css";

const root = document.getElementById("root");
if (!root) throw new Error("#root 요소가 없습니다.");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
