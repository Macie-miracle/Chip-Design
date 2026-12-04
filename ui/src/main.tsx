import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

// No StrictMode: the undo history lives in refs updated inside state updaters.
createRoot(document.getElementById("root")!).render(<App />);
