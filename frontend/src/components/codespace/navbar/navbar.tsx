"use client";

import ProjectName from "./projectname";
import Link from "next/link";
import {PanelLeftClose, PanelLeftOpen, Search, Server} from "lucide-react";
import {Button} from "@/components/ui/button";
import ThemePicker from "@/components/themepicker";
import Logo from "@/components/logo";
import UserDropdown from "@/components/userDropdown";
import SettingsDropdown from "@/components/codespace/navbar/settingsDropdown";
import {Input} from "@/components/ui/input";
import {Dispatch, SetStateAction, useState} from "react";

export default function Navbar({
    showExplorer,
    setShowExplorer,
}: {
    showExplorer: boolean;
    setShowExplorer: Dispatch<SetStateAction<boolean>>;
}) {
    const [searchTerm, setSearchTerm] = useState("");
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
                <ThemePicker />
                <SettingsDropdown />
                <UserDropdown />
            </div>
        </header>
    );
}
