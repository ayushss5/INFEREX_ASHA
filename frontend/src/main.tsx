import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/anek-devanagari/standard.css";
import "@fontsource-variable/anek-bangla/standard.css";
import "@fontsource-variable/anek-latin/standard.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/register.css";
import "./styles/supervisor.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
