import { getAccessToken } from "@/lib/auth";
import { API } from "@/lib/api";

export type PackageEntry = {
  name: string;
  version: string;
};

export type FileEntry = {
  name: string;
  type: "file" | "folder";
  locked?: boolean;
};

export type ScriptEntry = {
  entrypoint: string;
};

export type Scripts = {
  build?: ScriptEntry | null;
  run?: ScriptEntry | null;
  test?: ScriptEntry | null;
};

export type ScriptFiles = {
  run?: File[] | null;
  build?: File[] | null;
  test?: File[] | null;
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
  docker_image: string | null;
  build_status: string;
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

export async function createEnvironment(
  payload: CreateEnvironmentPayload,
  scriptFiles: ScriptFiles = {},
  workspaceFiles: File[] = [],
): Promise<Environment> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated");

  const fd = new FormData();
  fd.append("spec", JSON.stringify(payload));

  // Workspace starter files — preserve relative path within the folder
  for (const file of workspaceFiles) {
    const rel = file.webkitRelativePath
      ? file.webkitRelativePath.split("/").slice(1).join("/")
      : file.name;
    fd.append("workspace_files", file, rel);
  }

  // Script phase files — preserve relative path within each phase folder
  for (const file of scriptFiles.run ?? []) {
    const rel = file.webkitRelativePath
      ? file.webkitRelativePath.split("/").slice(1).join("/")
      : file.name;
    fd.append("run_files", file, rel);
  }
  for (const file of scriptFiles.build ?? []) {
    const rel = file.webkitRelativePath
      ? file.webkitRelativePath.split("/").slice(1).join("/")
      : file.name;
    fd.append("build_files", file, rel);
  }
  for (const file of scriptFiles.test ?? []) {
    const rel = file.webkitRelativePath
      ? file.webkitRelativePath.split("/").slice(1).join("/")
      : file.name;
    fd.append("test_files", file, rel);
  }

  const r = await fetch(`${API.foundry}/api/environments`, {
    method: "POST",
    // No Content-Type header — browser sets multipart boundary automatically
    headers: { Authorization: `Bearer ${token}` },
    body: fd,
  });
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to create environment");
  return r.json();
}

export async function fetchEnvironments(): Promise<Environment[]> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated");
  const r = await fetch(`${API.foundry}/api/environments`, {
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
  });
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to load environments");
  return r.json();
}
