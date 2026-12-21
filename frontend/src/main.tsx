import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router";

import App from "./App";
import { cleanUnwantedTrackingParams } from "./app/cleanTrackingParams";
import { AppProviders } from "./app/providers";
import "./styles/index.css";

cleanUnwantedTrackingParams();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AppProviders>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </AppProviders>
  </React.StrictMode>,
);
