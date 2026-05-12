import axios from "axios";
import { clearAccessToken } from "../auth/token.js";

/**
 * In `npm run dev`, empty baseURL uses the Vite proxy (see vite.config.js).
 * In `npm run preview` / static hosting without proxy, requests must hit the API host
 * or every `/auth/*` call returns HTML/404 from the SPA server.
 */
function resolveApiBaseURL() {
  const raw = import.meta.env.VITE_API_BASE_URL;
  // Docker/nginx: build with VITE_API_BASE_URL="" so requests stay same-origin (proxied).
  if (raw === "") return "";
  const env = typeof raw === "string" ? raw.trim() : "";
  if (env) return env;
  if (import.meta.env.DEV) return "";
  return "http://127.0.0.1:8000";
}

export function absMediaUrl(relativePath) {
  if (!relativePath || typeof relativePath !== "string") return "";
  if (/^https?:\/\//i.test(relativePath)) return relativePath;
  const base = resolveApiBaseURL().replace(/\/$/, "");
  const p = relativePath.startsWith("/") ? relativePath : `/${relativePath}`;
  return `${base}${p}`;
}

const baseURL = resolveApiBaseURL();

export const apiClient = axios.create({
  baseURL,
  headers: { "Content-Type": "application/json" },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("quiz_editor_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401 && err.config?.headers?.Authorization) {
      clearAccessToken();
      const path = window.location.pathname;
      if (path !== "/login" && path !== "/register") {
        window.location.assign("/login");
      }
    }
    const msg = err.response?.data?.detail;
    let text = Array.isArray(msg)
      ? msg.map((m) => m.msg || m).join("; ")
      : typeof msg === "string"
        ? msg
        : err.message;
    if (
      err.response?.status === 404 &&
      (text === "Not Found" || text === "Not found") &&
      typeof err.config?.url === "string" &&
      err.config.url.includes("/auth/")
    ) {
      text =
        "Auth API returned 404. Restart the backend after `pip install -r requirements.txt`; open /docs and confirm POST /auth/register exists. " +
        "Use `npm run dev` (proxy), or set VITE_API_BASE_URL=http://127.0.0.1:8000 for preview/production builds.";
    }
    return Promise.reject(new Error(text || "Request failed"));
  },
);
