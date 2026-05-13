"use client";

import ProjectName from "./projectname";
import Link from "next/link";
import {
    FlaskConical,
    PanelLeftClose,
    PanelLeftOpen,
    Search,
} from "lucide-react";
import {Button} from "@/components/ui/button";
import ThemePicker from "@/components/themepicker";
import Logo from "@/components/logo";
import UserDropdown from "@/components/userDropdown";
import SettingsDropdown from "@/components/codespace/navbar/settingsDropdown";
import {Dispatch, SetStateAction, useContext, useEffect, useState} from "react";
import {ProjectContext} from "@/components/codespace/projectContext";
import {LaymanContext, TabData} from "react-layman";
import CommandPalette from "./commandPalette";

export default function Navbar({
    showExplorer,
    setShowExplorer,
}: {
    showExplorer: boolean;
    setShowExplorer: Dispatch<SetStateAction<boolean>>;
}) {
    const [paletteOpen, setPaletteOpen] = useState(false);
    const {socket, isInstructor, hasTestScript} = useContext(ProjectContext);
    const {layoutDispatch} = useContext(LaymanContext);

    // Ctrl+K opens the command palette
    useEffect(() => {
        const handler = (e: KeyboardEvent) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "k") {
                e.preventDefault();
                setPaletteOpen((v) => !v);
            }
        };
        window.addEventListener("keydown", handler);
        return () => window.removeEventListener("keydown", handler);
    }, []);

    const handleRunTest = () => {
        socket?.emit(
            "runScript",
            {},
            (response: {
                success: boolean;
                terminalId?: string;
                error?: string;
            }) => {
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
    };

    return (
        <>
            <header className="top-0 flex h-12 shrink-0 items-center justify-between gap-2 pr-3 py-2">
                <div className="flex gap-2 items-center">
                    <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => setShowExplorer(!showExplorer)}
                    >
                        {showExplorer ? <PanelLeftClose /> : <PanelLeftOpen />}
                    </Button>
                    <Link href="/">
                        <Button
                            size="icon"
                            variant="ghost"
                            className="[&_svg]:size-6"
                        >
                            <Logo size={8} />
                        </Button>
                    </Link>
                    <ProjectName />
                </div>
                <div className="flex-1 mx-20 max-w-96">
                    <button
                        className="flex w-full items-center gap-2 h-8 px-3 rounded-md bg-accent text-sm text-muted-foreground hover:bg-accent/80 border-0"
                        onClick={() => setPaletteOpen(true)}
                    >
                        <Search className="size-4 shrink-0" />
                        <span className="flex-1 text-left truncate">Search files or commands…</span>
                        <kbd className="ml-auto text-xs opacity-50 hidden sm:inline">⌘K</kbd>
                    </button>
                </div>
                <div className="flex gap-2 items-center">
                    {isInstructor && hasTestScript && (
                        <Button
                            size="sm"
                            onClick={handleRunTest}
                            className="gap-1 bg-green-500/25 text-green-500"
                        >
                            <FlaskConical className="size-4" />
                            Test
                        </Button>
                    )}
                    <ThemePicker />
                    <SettingsDropdown />
                    <UserDropdown />
                </div>
            </header>
            <CommandPalette
                open={paletteOpen}
                onOpenChange={setPaletteOpen}
                showExplorer={showExplorer}
                setShowExplorer={setShowExplorer}
            />
        </>
    );
}
