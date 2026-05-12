import { clearAccessToken, setAccessToken } from "../auth/token.js";
import { apiClient } from "./client.js";

export async function login(username, password) {
  const { data } = await apiClient.post("/auth/login", { username, password });
  setAccessToken(data.access_token);
  return data;
}

export async function register(username, password) {
  const { data } = await apiClient.post("/auth/register", { username, password });
  setAccessToken(data.access_token);
  return data;
}

export async function me() {
  const { data } = await apiClient.get("/auth/me");
  return data;
}

export function logout() {
  clearAccessToken();
}
