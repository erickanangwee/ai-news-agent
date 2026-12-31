import React from "react";
import ReactDOM from "react-dom/client";
import { HashRouter } from "react-router-dom";
import App from "./App";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {/* Pages only knows real files, so routes live after the #, which is never
        sent to the server. Refreshing /#/archive therefore works. */}
    <HashRouter>
      <App />
    </HashRouter>
  </React.StrictMode>,
);
