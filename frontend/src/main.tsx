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

// When an existing PWA service worker updates in the background, reload once so
// returning users immediately receive the latest compiled JS/CSS without manual hard-refresh.
if (typeof window !== "undefined" && "serviceWorker" in navigator) {
  const hadController = Boolean(navigator.serviceWorker.controller);
  let reloadedForUpdate = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadController || reloadedForUpdate) return;
    reloadedForUpdate = true;
    window.location.reload();
  });
  void navigator.serviceWorker.getRegistration?.().then((reg) => reg?.update()).catch(() => {});
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
