import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

const googleFontsLink = document.getElementById("google-fonts") as HTMLLinkElement | null;
if (googleFontsLink) {
  googleFontsLink.media = "all";
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
