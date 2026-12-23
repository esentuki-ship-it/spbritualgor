import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter } from "react-router-dom"

import App from "./App.tsx"
import styles from "./index.css?inline"

// Keep the initial HTML paint independent of a render-blocking CSS request.
// Install the bundled styles before mounting the app to avoid unstyled controls.
const stylesheet = document.createElement("style")
stylesheet.textContent = styles
document.head.appendChild(stylesheet)

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    void navigator.serviceWorker.getRegistrations().then((registrations) => {
      for (const registration of registrations) void registration.unregister()
    })
  })
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
