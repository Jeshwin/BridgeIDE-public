import { API } from "@/lib/api";

const TOKEN_KEY = "auth_token";
const COOKIE_NAME = "auth_token";
const COOKIE_MAX_AGE = 7 * 24 * 60 * 60;

/** Dispatched when the auth token is set (e.g. after OAuth callback). */
export const AUTH_TOKEN_SET_EVENT = "auth-token-set";

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setAccessToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, token);
  document.cookie = `${COOKIE_NAME}=${encodeURIComponent(token)}; path=/; max-age=${COOKIE_MAX_AGE}; samesite=lax`;
}

export function removeAccessToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  document.cookie = `${COOKIE_NAME}=; path=/; max-age=0`;
}

/** Canvas sign-in: same-origin so it works on any domain (Next rewrites to doorman). */
export function getCanvasLoginUrl(): string {
  return `${API.doorman}/auth/canvas`;
}

/** Decode JWT payload without verifying signature (client-side only). */
export function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    return JSON.parse(atob(token.split(".")[1]));
  } catch {
    return null;
  }
}
