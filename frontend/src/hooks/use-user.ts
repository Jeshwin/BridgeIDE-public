"use client";

import { useCallback, useEffect, useState } from "react";
import { API } from "@/lib/api";
import { getAccessToken, AUTH_TOKEN_SET_EVENT } from "@/lib/auth";

export interface AuthUser {
  id: string;
  email: string;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
}

function normalizeUser(data: unknown): AuthUser | null {
  if (!data || typeof data !== "object") return null;
  const o = data as Record<string, unknown>;
  const id = o.id != null ? String(o.id) : "";
  const email = typeof o.email === "string" ? o.email : "";
  const username = typeof o.username === "string" ? o.username : email.split("@")[0] || "user";
  const display_name = o.display_name != null && o.display_name !== "" ? String(o.display_name) : null;
  const avatar_url = o.avatar_url != null && o.avatar_url !== "" ? String(o.avatar_url) : null;
  if (!id && !email) return null;
  return { id, email, username, display_name, avatar_url };
}

export function useUser(): { user: AuthUser | null; loading: boolean } {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchUser = useCallback(() => {
    const token = getAccessToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    fetch(`${API.doorman}/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => setUser(normalizeUser(data)))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchUser();
  }, [fetchUser]);

  useEffect(() => {
    const handler = () => fetchUser();
    window.addEventListener(AUTH_TOKEN_SET_EVENT, handler);
    return () => window.removeEventListener(AUTH_TOKEN_SET_EVENT, handler);
  }, [fetchUser]);

  return { user, loading };
}
