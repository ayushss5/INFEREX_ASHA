import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/anek-devanagari/wght.css";
import "@fontsource-variable/anek-bangla/wght.css";
import "@fontsource-variable/anek-latin/wght.css";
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
