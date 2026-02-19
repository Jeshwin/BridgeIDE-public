import { getAccessToken } from "@/lib/auth";
import { API } from "@/lib/api";

async function foundryFetch(path: string, options?: RequestInit): Promise<Response> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated");
  return fetch(`${API.foundry}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(options?.headers ?? {}),
    },
  });
}

export type PackageEntry = {
  name: string;
  version: string;
};

export type FileEntry = {
  name: string;
  type: "file" | "folder";
  locked?: boolean;
};

export type Scripts = {
  build?: string;
  run?: string;
  test?: string;
};

export type Environment = {
  id: string;
  name: string;
  owner_id: string;
  language: string;
  language_version: string;
  packages: PackageEntry[];
  file_structure: FileEntry[];
  scripts: Scripts;
  course_id: number | null;
  assignment_id: number | null;
  created_at: string;
  updated_at: string;
};

export type CreateEnvironmentPayload = {
  name: string;
  language: string;
  language_version: string;
  packages: PackageEntry[];
  file_structure: FileEntry[];
  scripts: Scripts;
  course_id?: number;
  assignment_id?: number;
};

export async function createEnvironment(payload: CreateEnvironmentPayload): Promise<Environment> {
  const r = await foundryFetch("/api/environments", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to create environment");
  return r.json();
}

export async function fetchEnvironments(): Promise<Environment[]> {
  const r = await foundryFetch("/api/environments");
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to load environments");
  return r.json();
}
