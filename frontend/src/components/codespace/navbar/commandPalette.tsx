"use client";

import {Dispatch, SetStateAction, useContext, useEffect, useState} from "react";
import {
    CommandDialog,
    CommandEmpty,
    CommandGroup,
    CommandInput,
    CommandItem,
    CommandList,
} from "@/components/ui/command";
import {
    File,
    FilePlus,
    FolderPlus,
    FlaskConical,
    PanelLeftOpen,
    SquareTerminal,
} from "lucide-react";
import {LaymanContext, TabData} from "react-layman";
import {ProjectContext} from "@/components/codespace/projectContext";
import {ProjectStructureContext} from "@/components/codespace/directorytree/projectStructureProvider";
import {ProjectStructure} from "@/components/codespace/directorytree/types";

function flattenFiles(
    structure: ProjectStructure,
    prefix = ""
): string[] {
    const files: string[] = [];
    for (const item of structure) {
        const path = prefix ? `${prefix}/${item.name}` : item.name;
        if (item.type === "file") {
            files.push(path);
        } else {
            files.push(...flattenFiles(item.items, path));
        }
    }
    return files;
}

interface SearchResult {
    file: string;
    line: number;
    text: string;
}

export default function CommandPalette({
    open,
    onOpenChange,
    showExplorer,
    setShowExplorer,
}: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    showExplorer: boolean;
    setShowExplorer: Dispatch<SetStateAction<boolean>>;
}) {
    const {socket, isInstructor, hasTestScript} = useContext(ProjectContext);
    const {projectStructure, setElementCreationState} = useContext(ProjectStructureContext);
    const {layoutDispatch} = useContext(LaymanContext);

    const [query, setQuery] = useState("");
    const [contentResults, setContentResults] = useState<SearchResult[]>([]);
    const [searching, setSearching] = useState(false);

    const allFiles = flattenFiles(projectStructure);

    // Fuzzy file filter
    const filteredFiles = query
        ? allFiles.filter((f) =>
              new RegExp(query.split("").join(".*"), "i").test(f)
          )
        : allFiles.slice(0, 20);

    // Content search with debounce
    useEffect(() => {
        if (!query || query.length < 2 || !socket) {
            setContentResults([]);
            return;
        }
        const id = setTimeout(() => {
            setSearching(true);
            socket.emit(
                "searchFiles",
                query,
                (results: SearchResult[]) => {
                    setContentResults(results ?? []);
                    setSearching(false);
                }
            );
        }, 400);
        return () => clearTimeout(id);
    }, [query, socket]);

    const openFile = (path: string) => {
        layoutDispatch({
            type: "addTabWithHeuristic",
            tab: new TabData(path.split("/").pop() ?? path, {
                path,
                type: "editor",
            }),
            heuristic: "center",
        });
        onOpenChange(false);
    };

    const handleRunTest = () => {
        socket?.emit(
            "runScript",
            {},
            (response: {success: boolean; terminalId?: string}) => {
                if (response?.success && response.terminalId) {
                    layoutDispatch({
                        type: "addTabWithHeuristic",
                        tab: new TabData("Test", {
                            icon: <FlaskConical className="size-4" />,
                            terminalId: response.terminalId,
                        }),
                        heuristic: "topright",
                    });
                }
            }
        );
        onOpenChange(false);
    };

    return (
        <CommandDialog open={open} onOpenChange={onOpenChange}>
            <CommandInput
                placeholder="Search files or type a command…"
                value={query}
                onValueChange={setQuery}
            />
            <CommandList>
                <CommandEmpty>
                    {searching ? "Searching…" : "No results found."}
                </CommandEmpty>

                {filteredFiles.length > 0 && (
                    <CommandGroup heading="Files">
                        {filteredFiles.map((path) => (
                            <CommandItem
                                key={path}
                                value={path}
                                onSelect={() => openFile(path)}
                            >
                                <File className="size-4" />
                                {path}
                            </CommandItem>
                        ))}
                    </CommandGroup>
                )}

                {contentResults.length > 0 && (
                    <CommandGroup heading="In files">
                        {contentResults.slice(0, 15).map((r, i) => (
                            <CommandItem
                                key={i}
                                value={`${r.file}:${r.line}`}
                                onSelect={() => openFile(r.file)}
                            >
                                <File className="size-4" />
                                <span className="truncate">
                                    <span className="text-muted-foreground mr-1">
                                        {r.file}:{r.line}
                                    </span>
                                    {r.text.trim()}
                                </span>
                            </CommandItem>
                        ))}
                    </CommandGroup>
                )}

                <CommandGroup heading="Actions">
                    <CommandItem
                        onSelect={() => {
                            setElementCreationState({
                                currentFile: "",
                                showInput: true,
                                itemType: "file",
                            });
                            onOpenChange(false);
                        }}
                    >
                        <FilePlus className="size-4" />
                        New File
                    </CommandItem>
                    <CommandItem
                        onSelect={() => {
                            setElementCreationState({
                                currentFile: "",
                                showInput: true,
                                itemType: "directory",
                            });
                            onOpenChange(false);
                        }}
                    >
                        <FolderPlus className="size-4" />
                        New Folder
                    </CommandItem>
                    <CommandItem
                        onSelect={() => {
                            setShowExplorer(!showExplorer);
                            onOpenChange(false);
                        }}
                    >
                        <PanelLeftOpen className="size-4" />
                        Toggle Sidebar
                    </CommandItem>
                    <CommandItem
                        onSelect={() => {
                            socket?.emit("createTerminal", {}, (response: {success: boolean; terminalId?: string}) => {
                                if (response?.success && response.terminalId) {
                                    layoutDispatch({
                                        type: "addTabWithHeuristic",
                                        tab: new TabData("Terminal", {
                                            terminalId: response.terminalId,
                                        }),
                                        heuristic: "topright",
                                    });
                                }
                            });
                            onOpenChange(false);
                        }}
                    >
                        <SquareTerminal className="size-4" />
                        New Terminal
                    </CommandItem>
                    {isInstructor && hasTestScript && (
                        <CommandItem onSelect={handleRunTest}>
                            <FlaskConical className="size-4" />
                            Run Test Script
                        </CommandItem>
                    )}
                </CommandGroup>
            </CommandList>
        </CommandDialog>
    );
}
