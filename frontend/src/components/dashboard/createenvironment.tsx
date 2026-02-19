"use client";

import { ChangeEvent, KeyboardEvent, useRef, useState } from "react";
import { File, Folder, Lock, Plus, X } from "lucide-react";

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
    courseId,
    triggerLabel = "Create Environment",
    onSuccess,
}: {
    courseId?: number;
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

    // ---- File structure helpers ----

    function handleAddFile() {
        setForm((prev) => ({
            ...prev,
            file_structure: [
                ...prev.file_structure,
                { name: "newfile.txt", type: "file", locked: false },
            ],
        }));
    }

    function handleAddFolder() {
        setForm((prev) => ({
            ...prev,
            file_structure: [
                ...prev.file_structure,
                { name: "newfolder", type: "folder", locked: false },
            ],
        }));
    }

    function handleFileNameChange(idx: number, name: string) {
        setForm((prev) => ({
            ...prev,
            file_structure: prev.file_structure.map((f, i) =>
                i === idx ? { ...f, name } : f
            ),
        }));
    }

    function handleRemoveFile(idx: number) {
        setForm((prev) => ({
            ...prev,
            file_structure: prev.file_structure.filter((_, i) => i !== idx),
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
                    course_id: courseId,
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
                        {/* File Structure */}
                        <div className="flex flex-col gap-1.5">
                            <Label>File Structure</Label>
                            <div className="rounded-md border bg-muted/20 min-h-[120px] p-2 flex flex-col gap-1">
                                {form.file_structure.length === 0 && (
                                    <p className="text-xs text-muted-foreground p-2">
                                        No files added yet
                                    </p>
                                )}
                                {form.file_structure.map((entry, idx) => (
                                    <div
                                        key={idx}
                                        className="flex items-center gap-1.5 group"
                                    >
                                        {entry.type === "folder" ? (
                                            <Folder className="size-3.5 text-muted-foreground shrink-0" />
                                        ) : (
                                            <File className="size-3.5 text-muted-foreground shrink-0" />
                                        )}
                                        <Input
                                            value={entry.name}
                                            onChange={(e) =>
                                                handleFileNameChange(
                                                    idx,
                                                    e.target.value
                                                )
                                            }
                                            className="h-6 text-xs px-1.5 flex-1"
                                        />
                                        {entry.locked && (
                                            <Lock className="size-3 text-muted-foreground shrink-0" />
                                        )}
                                        <button
                                            type="button"
                                            onClick={() =>
                                                handleRemoveFile(idx)
                                            }
                                            className="opacity-0 group-hover:opacity-100 rounded hover:bg-muted p-0.5"
                                            aria-label={`Remove ${entry.name}`}
                                        >
                                            <X className="size-3" />
                                        </button>
                                    </div>
                                ))}
                            </div>
                            <div className="flex gap-2">
                                <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="flex-1 text-xs"
                                    onClick={handleAddFile}
                                >
                                    <File className="size-3" />
                                    Add File
                                </Button>
                                <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="flex-1 text-xs"
                                    onClick={handleAddFolder}
                                >
                                    <Folder className="size-3" />
                                    Add Folder
                                </Button>
                            </div>
                        </div>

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
