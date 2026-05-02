import {getAccessToken} from "@/lib/auth";
import {API} from "@/lib/api";

export type PackageEntry = {
    name: string;
    version: string;
};

export type FileEntry = {
    name: string;
    type: "file" | "folder";
    locked?: boolean;
    children?: FileEntry[];
};

// Single test script — handles build + run + evaluation internally.
export type Scripts = {entrypoint: string} | null;

export type Environment = {
    id: string;
    name: string;
    owner_id: string;
    language: string;
    language_version: string;
    packages: PackageEntry[];
    file_structure: FileEntry[];
    scripts: Scripts;
    docker_image: string | null;
    build_status: string;
    created_at: string;
    updated_at: string;
};

export type Project = {
    id: string;
    name: string;
    slug: string;
    user_id: string;
    group_canvas_id: number | null;
    environment_id: string;
    course_id: number;
    assignment_id: number;
    container_name: string;
    working_dir: string;
    docker_image: string;
    status: string;
    created_at: string;
    updated_at: string;
};

export type ProjectOwner = {
  display_name: string | null;
  email: string | null;
  canvas_id: number | null;
};

export type ProjectListItem = Project & { owner: ProjectOwner | null };

export type CreateEnvironmentPayload = {
    name: string;
    language: string;
    language_version: string;
    packages: PackageEntry[];
    file_structure: FileEntry[];
    scripts: Scripts;
    testFiles?: File[];
};

function authHeaders(): HeadersInit {
    const token = getAccessToken();
    if (!token) throw new Error("Not authenticated");
    return {Authorization: `Bearer ${token}`};
}

export async function createEnvironment(
    payload: CreateEnvironmentPayload,
    workspaceFiles: File[] = []
): Promise<Environment> {
    const headers = authHeaders();

    const {testFiles, ...spec} = payload;

    const fd = new FormData();
    fd.append("spec", JSON.stringify(spec));

    for (const file of workspaceFiles) {
        const rel = file.webkitRelativePath
            ? file.webkitRelativePath.split("/").slice(1).join("/")
            : file.name;
        fd.append("workspace_files", file, rel);
    }

    for (const file of testFiles ?? []) {
        const rel = file.webkitRelativePath
            ? file.webkitRelativePath.split("/").slice(1).join("/")
            : file.name;
        fd.append("test_files", file, rel);
    }

    const r = await fetch(`${API.foundry}/api/environments`, {
        method: "POST",
        headers,
        body: fd,
    });
    if (!r.ok)
        throw new Error(
            r.status === 401 ? "Sign in again" : "Failed to create environment"
        );
    return r.json();
}

export async function fetchEnvironments(): Promise<Environment[]> {
    const r = await fetch(`${API.foundry}/api/environments`, {
        headers: {...authHeaders(), "Content-Type": "application/json"},
    });
    if (!r.ok)
        throw new Error(
            r.status === 401 ? "Sign in again" : "Failed to load environments"
        );
    return r.json();
}

export async function fetchEnvironment(envId: string): Promise<Environment> {
    const r = await fetch(`${API.foundry}/api/environments/${envId}`, {
        headers: {...authHeaders(), "Content-Type": "application/json"},
    });
    if (!r.ok)
        throw new Error(
            r.status === 401 ? "Sign in again" : "Failed to load environment"
        );
    return r.json();
}

export async function fetchAssignmentEnvironment(
    courseId: number,
    assignmentId: number
): Promise<Environment | null> {
    const r = await fetch(
        `${API.foundry}/api/assignments/${courseId}/${assignmentId}/environment`,
        {headers: authHeaders()}
    );
    if (r.status === 404) return null;
    if (!r.ok)
        throw new Error(
            r.status === 401
                ? "Sign in again"
                : "Failed to load assignment environment"
        );
    return r.json();
}

export async function setAssignmentEnvironment(
    courseId: number,
    assignmentId: number,
    environmentId: string
): Promise<void> {
    const r = await fetch(
        `${API.foundry}/api/assignments/${courseId}/${assignmentId}/environment`,
        {
            method: "PUT",
            headers: {...authHeaders(), "Content-Type": "application/json"},
            body: JSON.stringify({environment_id: environmentId}),
        }
    );
    if (!r.ok)
        throw new Error(
            r.status === 401 ? "Sign in again" : "Failed to set environment"
        );
}

export async function getProjectEnvironment(
    slug: string
): Promise<{scripts: Scripts; file_structure: FileEntry[]} | null> {
    const r = await fetch(`${API.foundry}/api/projects/${slug}/environment`, {
        headers: authHeaders(),
    });
    if (r.status === 404) return null;
    if (!r.ok) return null;
    return r.json();
}

export async function getOrCreateProject(
    courseId: number,
    assignmentId: number,
    groupCanvasId?: number | null
): Promise<Project> {
    const params =
        groupCanvasId != null ? `?group_canvas_id=${groupCanvasId}` : "";
    const r = await fetch(
        `${API.foundry}/api/projects/me/${courseId}/${assignmentId}${params}`,
        {headers: authHeaders()}
    );
    if (r.status === 404)
        throw new Error("No environment assigned to this assignment yet");
    if (r.status === 409) {
        const body = await r.json().catch(() => ({}));
        throw new Error(body.error ?? "Environment is still building");
    }
    if (!r.ok)
        throw new Error(
            r.status === 401 ? "Sign in again" : "Failed to provision workspace"
        );
    return r.json();
}

export async function listProjectsForAssignment(
  courseId: number,
  assignmentId: number,
): Promise<ProjectListItem[]> {
  const r = await fetch(
    `${API.foundry}/api/projects/course/${courseId}/assignment/${assignmentId}`,
    { headers: authHeaders() },
  );
  if (r.status === 401) throw new Error("Sign in again");
  if (r.status === 403) throw new Error("Staff only");
  if (!r.ok) throw new Error("Failed to load workspaces");
  return r.json();
}

export async function getProjectBySlug(slug: string): Promise<Project> {
  const r = await fetch(
    `${API.foundry}/api/projects/by-slug/${encodeURIComponent(slug)}`,
    { headers: authHeaders() },
  );
  if (r.status === 401) throw new Error("Sign in again");
  if (r.status === 403) throw new Error("You don't have access to this workspace");
  if (r.status === 404) throw new Error("Workspace not found");
  if (r.status === 503) throw new Error("Workspace failed to start");
  if (!r.ok) throw new Error("Failed to open workspace");
  return r.json();
}
