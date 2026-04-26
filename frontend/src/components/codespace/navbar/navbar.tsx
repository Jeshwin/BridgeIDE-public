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
import {Input} from "@/components/ui/input";
import {Dispatch, SetStateAction, useContext, useEffect, useState} from "react";
import {ProjectContext} from "@/components/codespace/projectContext";
import {LaymanContext, TabData} from "react-layman";

export default function Navbar({
    showExplorer,
    setShowExplorer,
}: {
    showExplorer: boolean;
    setShowExplorer: Dispatch<SetStateAction<boolean>>;
}) {
    const [searchTerm, setSearchTerm] = useState("");
    const {socket, isInstructor, hasTestScript} = useContext(ProjectContext);
    const {layoutDispatch} = useContext(LaymanContext);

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
            <div className="flex-1 mx-20 max-w-96 relative">
                <Input
                    className="pl-7 h-8 bg-accent border-0 focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="Search"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                />
                <Search className="size-4 absolute top-2 left-2 text-accent-foreground" />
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
    );
}
