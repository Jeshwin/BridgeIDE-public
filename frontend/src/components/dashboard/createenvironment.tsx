"use client";

import { ChangeEvent, KeyboardEvent, useRef, useState } from "react";
import { ChevronDown, ChevronRight, File, Folder, Lock, LockOpen, Plus, X } from "lucide-react";

import {
    Dialog,
    DialogClose,
    DialogContent,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from "@/components/ui/select";

import {
    CIcon,
    CppIcon,
    JavaIcon,
    NodeJSIcon,
    PythonIcon,
    RIcon,
} from "@/components/icons/languages/icons";
import {
    createEnvironment,
    type FileEntry,
    type PackageEntry,
    type ScriptFiles,
    type Scripts,
} from "@/lib/foundry";
import { errMsg } from "@/lib/utils";

// ---- Language / version definitions ----

type LanguageOption = {
    value: string;
    label: string;
    Icon: (props: React.SVGProps<SVGSVGElement>) => JSX.Element;
    versions: string[];
};

const LANGUAGES: LanguageOption[] = [
    {
        value: "python",
        label: "Python",
        Icon: PythonIcon,
        versions: ["3.12", "3.11", "3.10", "3.9"],
    },
    {
        value: "nodejs",
        label: "Node.js",
        Icon: NodeJSIcon,
        versions: ["22", "20", "18"],
    },
    {
        value: "c",
        label: "C",
        Icon: CIcon,
        versions: ["C17", "C11", "C99"],
    },
    {
        value: "cpp",
        label: "C++",
        Icon: CppIcon,
        versions: ["C++23", "C++20", "C++17"],
    },
    {
        value: "java",
        label: "Java",
        Icon: JavaIcon,
        versions: ["21", "17", "11"],
    },
    {
        value: "r",
        label: "R",
        Icon: RIcon,
        versions: ["4.4", "4.3", "4.2"],
    },
];

// ---- File tree helpers ----

// A path is an array of indices into nested children arrays, e.g. [0, 2, 1]
type TreePath = number[];

function getNode(tree: FileEntry[], path: TreePath): FileEntry {
    let node: FileEntry = tree[path[0]];
    for (let i = 1; i < path.length; i++) {
        node = node.children![path[i]];
    }
    return node;
}

function updateNode(
    tree: FileEntry[],
    path: TreePath,
    updater: (node: FileEntry) => FileEntry,
): FileEntry[] {
    if (path.length === 1) {
        return tree.map((n, i) => (i === path[0] ? updater(n) : n));
    }
    return tree.map((n, i) => {
        if (i !== path[0]) return n;
        return { ...n, children: updateNode(n.children ?? [], path.slice(1), updater) };
    });
}

function removeNode(tree: FileEntry[], path: TreePath): FileEntry[] {
    if (path.length === 1) {
        return tree.filter((_, i) => i !== path[0]);
    }
    return tree.map((n, i) => {
        if (i !== path[0]) return n;
        return { ...n, children: removeNode(n.children ?? [], path.slice(1)) };
    });
}

function addNode(tree: FileEntry[], path: TreePath, entry: FileEntry): FileEntry[] {
    // path points to the folder to add into; empty path = root
    if (path.length === 0) {
        return [...tree, entry];
    }
    return tree.map((n, i) => {
        if (i !== path[0]) return n;
        if (path.length === 1) {
            return { ...n, children: [...(n.children ?? []), entry] };
        }
        return { ...n, children: addNode(n.children ?? [], path.slice(1), entry) };
    });
}

// ---- Nested tree editor component ----

type TreeEditorProps = {
    tree: FileEntry[];
    onChange: (tree: FileEntry[]) => void;
};

function TreeEditor({ tree, onChange }: TreeEditorProps) {
    // Selected folder path for adding items; null = root
    const [selectedFolder, setSelectedFolder] = useState<TreePath | null>(null);

    function handleAddFile() {
        const path = selectedFolder ?? [];
        onChange(addNode(tree, path, { name: "newfile.txt", type: "file", locked: false }));
    }

    function handleAddFolder() {
        const path = selectedFolder ?? [];
        onChange(addNode(tree, path, { name: "newfolder", type: "folder", locked: false, children: [] }));
    }

    function handleRename(path: TreePath, name: string) {
        onChange(updateNode(tree, path, (n) => ({ ...n, name })));
    }

    function handleToggleLock(path: TreePath) {
        onChange(updateNode(tree, path, (n) => ({ ...n, locked: !n.locked })));
    }

    function handleRemove(path: TreePath) {
        onChange(removeNode(tree, path));
    }

    function handleSelect(path: TreePath, type: "file" | "folder") {
        if (type === "folder") {
            setSelectedFolder(path);
        } else {
            // Select the parent folder if a file is clicked
            setSelectedFolder(path.length > 1 ? path.slice(0, -1) : null);
        }
    }

    return (
        <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between">
                <Label>File Structure</Label>
                <div className="flex gap-1">
                    <Button type="button" variant="ghost" size="sm" className="h-6 px-2 text-xs" onClick={handleAddFile}>
                        <File className="size-3 mr-1" /> File
                    </Button>
                    <Button type="button" variant="ghost" size="sm" className="h-6 px-2 text-xs" onClick={handleAddFolder}>
                        <Folder className="size-3 mr-1" /> Folder
                    </Button>
                </div>
            </div>
            {selectedFolder !== null && (
                <p className="text-xs text-muted-foreground">
                    Adding into:{" "}
                    <span className="font-mono">{getNode(tree, selectedFolder).name}</span>{" "}
                    <button
                        type="button"
                        className="underline"
                        onClick={() => setSelectedFolder(null)}
                    >
                        (switch to root)
                    </button>
                </p>
            )}
            <div className="rounded-md border bg-muted/20 min-h-[120px] p-2 flex flex-col gap-0.5 overflow-y-auto max-h-64">
                {tree.length === 0 && (
                    <p className="text-xs text-muted-foreground p-2">No files added yet</p>
                )}
                <TreeNodes
                    nodes={tree}
                    path={[]}
                    selectedFolder={selectedFolder}
                    onSelect={handleSelect}
                    onRename={handleRename}
                    onToggleLock={handleToggleLock}
                    onRemove={handleRemove}
                />
            </div>
        </div>
    );
}

type TreeNodesProps = {
    nodes: FileEntry[];
    path: TreePath;
    selectedFolder: TreePath | null;
    onSelect: (path: TreePath, type: "file" | "folder") => void;
    onRename: (path: TreePath, name: string) => void;
    onToggleLock: (path: TreePath) => void;
    onRemove: (path: TreePath) => void;
};

function TreeNodes({
    nodes,
    path,
    selectedFolder,
    onSelect,
    onRename,
    onToggleLock,
    onRemove,
}: TreeNodesProps) {
    return (
        <>
            {nodes.map((node, i) => {
                const nodePath = [...path, i];
                const isSelectedFolder =
                    node.type === "folder" &&
                    selectedFolder !== null &&
                    nodePath.length === selectedFolder.length &&
                    nodePath.every((v, j) => v === selectedFolder[j]);

                return (
                    <TreeNodeRow
                        key={i}
                        node={node}
                        path={nodePath}
                        depth={path.length}
                        isSelectedFolder={isSelectedFolder}
                        selectedFolder={selectedFolder}
                        onSelect={onSelect}
                        onRename={onRename}
                        onToggleLock={onToggleLock}
                        onRemove={onRemove}
                    />
                );
            })}
        </>
    );
}

type TreeNodeRowProps = {
    node: FileEntry;
    path: TreePath;
    depth: number;
    isSelectedFolder: boolean;
    selectedFolder: TreePath | null;
    onSelect: (path: TreePath, type: "file" | "folder") => void;
    onRename: (path: TreePath, name: string) => void;
    onToggleLock: (path: TreePath) => void;
    onRemove: (path: TreePath) => void;
};

function TreeNodeRow({
    node,
    path,
    depth,
    isSelectedFolder,
    selectedFolder,
    onSelect,
    onRename,
    onToggleLock,
    onRemove,
}: TreeNodeRowProps) {
    const [open, setOpen] = useState(true);
    const isFolder = node.type === "folder";

    return (
        <>
            <div
                className={`flex items-center gap-1 group rounded px-1 py-0.5 cursor-pointer ${isSelectedFolder ? "bg-muted" : "hover:bg-muted/50"}`}
                style={{ paddingLeft: `${depth * 14 + 4}px` }}
                onClick={() => onSelect(path, node.type)}
            >
                {isFolder ? (
                    <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); setOpen((v) => !v); }}
                        className="shrink-0 text-muted-foreground"
                    >
                        {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
                    </button>
                ) : (
                    <span className="size-3 shrink-0" />
                )}
                {isFolder ? (
                    <Folder className="size-3.5 text-muted-foreground shrink-0" />
                ) : (
                    <File className="size-3.5 text-muted-foreground shrink-0" />
                )}
                <Input
                    value={node.name}
                    onChange={(e) => onRename(path, e.target.value)}
                    onClick={(e) => e.stopPropagation()}
                    className="h-5 text-xs px-1 flex-1 border-transparent bg-transparent focus:border-input focus:bg-background"
                />
                <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); onToggleLock(path); }}
                    className="shrink-0 opacity-50 hover:opacity-100"
                    title={node.locked ? "Unlock file" : "Lock file"}
                >
                    {node.locked ? (
                        <Lock className="size-3 text-foreground" />
                    ) : (
                        <LockOpen className="size-3 text-muted-foreground" />
                    )}
                </button>
                <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); onRemove(path); }}
                    className="opacity-0 group-hover:opacity-100 shrink-0 rounded hover:bg-muted p-0.5"
                    aria-label={`Remove ${node.name}`}
                >
                    <X className="size-3" />
                </button>
            </div>
            {isFolder && open && (node.children ?? []).length > 0 && (
                <TreeNodes
                    nodes={node.children ?? []}
                    path={path}
                    selectedFolder={selectedFolder}
                    onSelect={onSelect}
                    onRename={onRename}
                    onToggleLock={onToggleLock}
                    onRemove={onRemove}
                />
            )}
        </>
    );
}

// ---- Form state ----

type ScriptFormEntry = {
    files: File[];
    entrypoint: string;
};

type FormState = {
    name: string;
    language: string;
    language_version: string;
    packageSearch: string;
    packages: PackageEntry[];
    file_structure: FileEntry[];
    workspaceFiles: File[];
    scripts: {
        build: ScriptFormEntry | null;
        run: ScriptFormEntry | null;
        test: ScriptFormEntry | null;
    };
};

const INITIAL_STATE: FormState = {
    name: "",
    language: "python",
    language_version: "3.11",
    packageSearch: "",
    packages: [],
    file_structure: [],
    workspaceFiles: [],
    scripts: { build: null, run: null, test: null },
};

// ---- Folder label helper ----

function folderLabel(files: File[]): string {
    if (!files.length) return "No folder selected";
    const folder = files[0].webkitRelativePath.split("/")[0];
    return `${folder}/ (${files.length} file${files.length === 1 ? "" : "s"})`;
}

// ---- Component ----

export default function CreateEnvironmentButton({
    triggerLabel = "Create Environment",
    onSuccess,
}: {
    triggerLabel?: string;
    onSuccess?: () => void;
}) {
    const [open, setOpen] = useState(false);
    const [form, setForm] = useState<FormState>(INITIAL_STATE);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    // Folder input refs
    const workspaceRef = useRef<HTMLInputElement>(null);
    const runRef = useRef<HTMLInputElement>(null);
    const buildRef = useRef<HTMLInputElement>(null);
    const testRef = useRef<HTMLInputElement>(null);

    const scriptRefs = { run: runRef, build: buildRef, test: testRef } as const;

    // ---- Language helpers ----

    const currentLang = LANGUAGES.find((l) => l.value === form.language) ?? LANGUAGES[0];

    function handleLanguageChange(lang: string) {
        const langDef = LANGUAGES.find((l) => l.value === lang)!;
        setForm((prev) => ({
            ...prev,
            language: lang,
            language_version: langDef.versions[0],
        }));
    }

    // ---- Package helpers ----

    function handleAddPackage() {
        const parts = form.packageSearch.trim().split(/\s+/);
        if (!parts[0]) return;
        const pkg: PackageEntry = {
            name: parts[0],
            version: parts[1] ?? "latest",
        };
        setForm((prev) => ({
            ...prev,
            packages: [...prev.packages, pkg],
            packageSearch: "",
        }));
    }

    function handlePackageKeyDown(e: KeyboardEvent<HTMLInputElement>) {
        if (e.key === "Enter") {
            e.preventDefault();
            handleAddPackage();
        }
    }

    function handleRemovePackage(idx: number) {
        setForm((prev) => ({
            ...prev,
            packages: prev.packages.filter((_, i) => i !== idx),
        }));
    }

    // ---- Workspace folder picker ----

    function handleWorkspaceFolderSelect(e: ChangeEvent<HTMLInputElement>) {
        const files = Array.from(e.target.files ?? []);
        setForm((prev) => ({ ...prev, workspaceFiles: files }));
    }

    // ---- Script folder pickers ----

    function handleScriptFolderSelect(
        key: keyof typeof form.scripts,
        e: ChangeEvent<HTMLInputElement>
    ) {
        const files = Array.from(e.target.files ?? []);
        setForm((prev) => ({
            ...prev,
            scripts: {
                ...prev.scripts,
                [key]: files.length
                    ? { files, entrypoint: prev.scripts[key]?.entrypoint ?? "" }
                    : null,
            },
        }));
    }

    function handleEntrypointChange(
        key: keyof typeof form.scripts,
        value: string
    ) {
        setForm((prev) => ({
            ...prev,
            scripts: {
                ...prev.scripts,
                [key]: {
                    files: prev.scripts[key]?.files ?? [],
                    entrypoint: value,
                },
            },
        }));
    }

    // ---- Submit ----

    async function handleSubmit() {
        setSubmitting(true);
        setError(null);
        try {
            const scriptsMeta: Scripts = {};
            if (form.scripts.build?.entrypoint)
                scriptsMeta.build = { entrypoint: form.scripts.build.entrypoint };
            if (form.scripts.run?.entrypoint)
                scriptsMeta.run = { entrypoint: form.scripts.run.entrypoint };
            if (form.scripts.test?.entrypoint)
                scriptsMeta.test = { entrypoint: form.scripts.test.entrypoint };

            const scriptFiles: ScriptFiles = {
                run: form.scripts.run?.files ?? null,
                build: form.scripts.build?.files ?? null,
                test: form.scripts.test?.files ?? null,
            };

            await createEnvironment(
                {
                    name: form.name.trim() || "Untitled Environment",
                    language: form.language,
                    language_version: form.language_version,
                    packages: form.packages,
                    file_structure: form.file_structure,
                    scripts: scriptsMeta,
                },
                scriptFiles,
                form.workspaceFiles,
            );
            onSuccess?.();
            setOpen(false);
            setForm(INITIAL_STATE);
        } catch (e) {
            setError(errMsg(e));
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <Dialog
            open={open}
            onOpenChange={(v) => {
                setOpen(v);
                if (!v) {
                    setForm(INITIAL_STATE);
                    setError(null);
                }
            }}
        >
            <DialogTrigger asChild>
                <Button>
                    <Plus className="size-4" />
                    {triggerLabel}
                </Button>
            </DialogTrigger>

            <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle>Create Environment</DialogTitle>
                </DialogHeader>

                <div className="grid grid-cols-2 gap-6">
                    {/* ---- Left column ---- */}
                    <div className="flex flex-col gap-4">
                        {/* Name */}
                        <div className="flex flex-col gap-1.5">
                            <Label htmlFor="env-name">Name</Label>
                            <Input
                                id="env-name"
                                placeholder="Example environment"
                                value={form.name}
                                onChange={(e) =>
                                    setForm((prev) => ({
                                        ...prev,
                                        name: e.target.value,
                                    }))
                                }
                            />
                        </div>

                        {/* Language + Version */}
                        <div className="flex flex-col gap-1.5">
                            <Label>Language</Label>
                            <div className="flex gap-2">
                                <Select
                                    value={form.language}
                                    onValueChange={handleLanguageChange}
                                >
                                    <SelectTrigger className="flex-1">
                                        <SelectValue />
                                    </SelectTrigger>
                                    <SelectContent>
                                        {LANGUAGES.map((l) => (
                                            <SelectItem
                                                key={l.value}
                                                value={l.value}
                                            >
                                                <div className="flex items-center gap-2">
                                                    <l.Icon className="size-4" />
                                                    {l.label}
                                                </div>
                                            </SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                                <Select
                                    value={form.language_version}
                                    onValueChange={(v) =>
                                        setForm((prev) => ({
                                            ...prev,
                                            language_version: v,
                                        }))
                                    }
                                >
                                    <SelectTrigger className="flex-1">
                                        <SelectValue />
                                    </SelectTrigger>
                                    <SelectContent>
                                        {currentLang.versions.map((v) => (
                                            <SelectItem key={v} value={v}>
                                                {v}
                                            </SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                        </div>

                        {/* Packages */}
                        <div className="flex flex-col gap-1.5">
                            <Label>Packages</Label>
                            <div className="flex gap-2">
                                <Input
                                    placeholder="numpy 1.26"
                                    value={form.packageSearch}
                                    onChange={(e) =>
                                        setForm((prev) => ({
                                            ...prev,
                                            packageSearch: e.target.value,
                                        }))
                                    }
                                    onKeyDown={handlePackageKeyDown}
                                />
                                <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    onClick={handleAddPackage}
                                >
                                    Add
                                </Button>
                            </div>
                            {form.packages.length > 0 && (
                                <div className="flex flex-wrap gap-1.5 mt-1">
                                    {form.packages.map((pkg, idx) => (
                                        <Badge
                                            key={idx}
                                            variant="secondary"
                                            className="flex items-center gap-1 pr-1"
                                        >
                                            {pkg.name} {pkg.version}
                                            <button
                                                type="button"
                                                onClick={() =>
                                                    handleRemovePackage(idx)
                                                }
                                                className="ml-0.5 rounded-full hover:bg-muted-foreground/20 p-0.5"
                                                aria-label={`Remove ${pkg.name}`}
                                            >
                                                <X className="size-3" />
                                            </button>
                                        </Badge>
                                    ))}
                                </div>
                            )}
                        </div>

                        {/* Scripts */}
                        <div className="flex flex-col gap-1.5">
                            <Label>Scripts</Label>
                            <div className="flex flex-col gap-3">
                                {(
                                    [
                                        ["build", "Build"],
                                        ["run", "Run"],
                                        ["test", "Test"],
                                    ] as [keyof typeof form.scripts, string][]
                                ).map(([key, label]) => (
                                    <div key={key} className="flex flex-col gap-1">
                                        <span className="text-xs text-muted-foreground font-medium">
                                            {label}
                                        </span>
                                        <div className="flex items-center gap-2">
                                            <input
                                                type="file"
                                                ref={scriptRefs[key]}
                                                // @ts-expect-error — webkitdirectory is non-standard
                                                webkitdirectory=""
                                                multiple
                                                className="hidden"
                                                onChange={(e) =>
                                                    handleScriptFolderSelect(key, e)
                                                }
                                            />
                                            <Button
                                                type="button"
                                                variant="outline"
                                                size="sm"
                                                className="text-xs shrink-0"
                                                onClick={() =>
                                                    scriptRefs[key].current?.click()
                                                }
                                            >
                                                Choose Folder
                                            </Button>
                                            <span className="text-xs text-muted-foreground truncate">
                                                {form.scripts[key]?.files.length
                                                    ? folderLabel(form.scripts[key]!.files)
                                                    : "No folder"}
                                            </span>
                                        </div>
                                        <Input
                                            placeholder="entrypoint (e.g. run.sh)"
                                            value={form.scripts[key]?.entrypoint ?? ""}
                                            onChange={(e) =>
                                                handleEntrypointChange(key, e.target.value)
                                            }
                                            className="text-xs"
                                        />
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>

                    {/* ---- Right column ---- */}
                    <div className="flex flex-col gap-4">
                        {/* File Structure — nested tree editor */}
                        <TreeEditor
                            tree={form.file_structure}
                            onChange={(tree) =>
                                setForm((prev) => ({ ...prev, file_structure: tree }))
                            }
                        />

                        {/* Workspace Starter Files */}
                        <div className="flex flex-col gap-1.5">
                            <Label>Starter Files</Label>
                            <p className="text-xs text-muted-foreground">
                                Upload a folder of starter files to pre-populate{" "}
                                <code>/workspace</code> in the image.
                            </p>
                            <div className="flex items-center gap-2">
                                <input
                                    type="file"
                                    ref={workspaceRef}
                                    // @ts-expect-error — webkitdirectory is non-standard
                                    webkitdirectory=""
                                    multiple
                                    className="hidden"
                                    onChange={handleWorkspaceFolderSelect}
                                />
                                <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="text-xs shrink-0"
                                    onClick={() => workspaceRef.current?.click()}
                                >
                                    Choose Folder
                                </Button>
                                <span className="text-xs text-muted-foreground truncate">
                                    {form.workspaceFiles.length
                                        ? folderLabel(form.workspaceFiles)
                                        : "No folder selected"}
                                </span>
                                {form.workspaceFiles.length > 0 && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            setForm((prev) => ({
                                                ...prev,
                                                workspaceFiles: [],
                                            }))
                                        }
                                        className="rounded hover:bg-muted p-0.5 shrink-0"
                                        aria-label="Clear workspace files"
                                    >
                                        <X className="size-3" />
                                    </button>
                                )}
                            </div>
                        </div>
                    </div>
                </div>

                {error && (
                    <p className="text-sm text-destructive mt-2">{error}</p>
                )}

                <DialogFooter className="mt-2">
                    <DialogClose asChild>
                        <Button type="button" variant="outline">
                            Cancel
                        </Button>
                    </DialogClose>
                    <Button
                        type="button"
                        onClick={handleSubmit}
                        disabled={submitting}
                    >
                        {submitting ? "Creating…" : "Create"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
