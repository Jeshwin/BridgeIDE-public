"use client";

import UserDropdown from "@/components/userDropdown";
import Logo from "@/components/logo";
import ThemePicker from "@/components/themepicker";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {
    Tooltip,
    TooltipContent,
    TooltipProvider,
    TooltipTrigger,
} from "@/components/ui/tooltip";
import {CircleHelp, Search} from "lucide-react";
import {useState} from "react";
import Link from "next/link";

export default function TopBar() {
    const [searchTerm, setSearchTerm] = useState("");

    return (
        <TooltipProvider delayDuration={0}>
            <header className="flex h-12 shrink-0 items-center justify-between gap-2 pr-3 py-2">
                {/* <div className="flex items-center gap-2 px-4">
                <SidebarTrigger className="-ml-1" />
            </div> */}
                <Button
                    variant="ghost"
                    className="flex items-center gap-2 mx-4"
                >
                    <Link href="/" className="flex items-center gap-2 mx-4">
                        <div>
                            <Logo size={6} />
                        </div>
                        <span className="truncate font-mono text-xl font-normal">
                            BridgeIDE
                        </span>
                    </Link>
                </Button>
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
                    <Tooltip>
                        <TooltipTrigger asChild>
                            <Button
                                variant="ghost"
                                size="sm"
                                className="size-10 p-2"
                            >
                                <CircleHelp />
                            </Button>
                        </TooltipTrigger>
                        <TooltipContent side="bottom" align="center">
                            Help
                        </TooltipContent>
                    </Tooltip>
                    <UserDropdown />
                </div>
            </header>
        </TooltipProvider>
    );
}
