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

export type CreateEnvironmentPayload = {
    name: string;
    language: string;
    language_version: string;
    packages: PackageEntry[];
    file_structure: FileEntry[];
    scripts: Scripts;
};

function authHeaders(): HeadersInit {
    const token = getAccessToken();
    if (!token) throw new Error("Not authenticated");
    return {Authorization: `Bearer ${token}`};
}

export async function createEnvironment(
    payload: CreateEnvironmentPayload,
    scriptFiles: ScriptFiles = {},
    workspaceFiles: File[] = []
): Promise<Environment> {
    const headers = authHeaders();

    //! DEBUG
    // console.log("[createEnvironment] payload:", JSON.stringify(payload, null, 2));
    // console.log("[createEnvironment] scriptFiles:", JSON.stringify(
    //   Object.fromEntries(
    //     Object.entries(scriptFiles).map(([k, v]) => [k, v?.map(f => f.name) ?? null])
    //   ), null, 2
    // ));
    // console.log("[createEnvironment] workspaceFiles:", workspaceFiles.map(f => f.name));

    const fd = new FormData();
    fd.append("spec", JSON.stringify(payload));

    for (const file of workspaceFiles) {
        const rel = file.webkitRelativePath
            ? file.webkitRelativePath.split("/").slice(1).join("/")
            : file.name;
        fd.append("workspace_files", file, rel);
    }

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

    //! DEBUG
    // console.log("[createEnvironment] FormData entries:");
    // for (const [key, val] of fd.entries()) {
    //   if (typeof val === "string") {
    //     console.log(`  ${key}:`, JSON.parse(val));
    //   } else {
    //     console.log(`  ${key}: File(${(val as File).name}, ${(val as File).size}b)`);
    //   }
    // }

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
