// Base URL for the backend API. In local dev / Docker Compose the frontend
// and backend share an origin (proxied by Vite or a reverse proxy), so this
// defaults to same-origin "/api". In production (e.g. Render, where the
// frontend and backend are separate services with separate URLs), set
// VITE_API_BASE_URL to the backend's full URL at build time.
const configured = import.meta.env.VITE_API_BASE_URL as string | undefined;

export const API_BASE = configured ? configured.replace(/\/$/, "") : "/api";

// Derive the ws:// or wss:// equivalent of API_BASE for the voice WebSocket.
export const WS_BASE = API_BASE.startsWith("http")
  ? API_BASE.replace(/^http/, "ws")
  : `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/api`;
