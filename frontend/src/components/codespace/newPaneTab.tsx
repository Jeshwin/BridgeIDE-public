"use client";

import {useContext, useState} from "react";
import {LaymanContext, TabData, useWindowContext} from "react-layman";
import {FileCode2, Terminal, Worm} from "lucide-react";
import ProjectStructureContext from "@/components/codespace/directorytree/projectStructureProvider";

export default function NewPaneTab() {
    const {path, tab} = useWindowContext();
    const {layoutDispatch} = useContext(LaymanContext);
    const {projectStructureDispatch} = useContext(ProjectStructureContext);
    const [showNewFile, setShowNewFile] = useState(false);
    const [fileName, setFileName] = useState("");

    const openTerminal = () => {
        const shellTab = new TabData("Shell", {
            icon: <Terminal className="size-4" />,
        });
        layoutDispatch({type: "addTab", path, tab: shellTab});
        layoutDispatch({type: "removeTab", path, tab});
    };

    const createFile = (e: React.FormEvent) => {
        e.preventDefault();
        const name = fileName.trim();
        if (!name) return;
        projectStructureDispatch({type: "addItem", itemPath: name, itemType: "file"});
        const editorTab = new TabData(name, {
            type: "editor",
            projectPath: name,
            icon: <Worm className="size-4" />,
        });
        layoutDispatch({type: "addTab", path, tab: editorTab});
        layoutDispatch({type: "removeTab", path, tab});
    };

    if (showNewFile) {
        return (
            <div className="w-full h-full flex flex-col items-center justify-center bg-muted gap-4">
                <p className="text-sm text-muted-foreground">
                    Enter a filename
                </p>
                <form onSubmit={createFile} className="flex gap-2">
                    <input
                        autoFocus
                        value={fileName}
                        onChange={(e) => setFileName(e.target.value)}
                        onBlur={() => setShowNewFile(false)}
                        placeholder="filename.py"
                        className="rounded border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                    <button
                        type="submit"
                        onMouseDown={(e) => e.preventDefault()}
                        className="rounded border bg-background px-3 py-1.5 text-sm hover:bg-accent transition-colors"
                    >
                        Create
                    </button>
                </form>
                <button
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => setShowNewFile(false)}
                    className="text-xs text-muted-foreground/60 hover:text-muted-foreground transition-colors"
                >
                    Cancel
                </button>
            </div>
        );
    }

    return (
        <div className="w-full h-full flex flex-col items-center justify-center bg-background gap-6">
            <p className="text-sm text-muted-foreground">
                Choose what to open in this pane
            </p>
            <div className="flex gap-4">
                <div
                    onClick={openTerminal}
                    className="flex flex-col items-center gap-2 rounded-lg border border-border bg-accent p-6 hover:bg-background transition-colors cursor-pointer"
                >
                    <Terminal className="size-8 text-muted-foreground" />
                    <span className="text-sm font-medium">New Terminal</span>
                </div>
                <div
                    onClick={() => setShowNewFile(true)}
                    className="flex flex-col items-center gap-2 rounded-lg border bg-accent p-6 hover:bg-background transition-colors cursor-pointer"
                >
                    <FileCode2 className="size-8 text-muted-foreground" />
                    <span className="text-sm font-medium">New File</span>
                </div>
            </div>
        </div>
    );
}
