"use client";

import {Button} from "@/components/ui/button";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuGroup,
    DropdownMenuItem,
    DropdownMenuLabel,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {CircleQuestionMark, LogOut, Settings2, Sparkles, User} from "lucide-react";
import {useRouter} from "next/navigation";
import {useEffect, useState} from "react";
import {Avatar, AvatarFallback, AvatarImage} from "@/components/ui/avatar";
import Link from "next/link";


export default function UserDropdown() {
    const avatarURL = "https://api.toucanny.net/avatar?userid=jprince2&w=256"

    

    return (
            <DropdownMenu>
                <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="sm" className="size-10 p-2">
                        <Avatar className="size-6 rounded-full">
                            <AvatarImage
                                src={avatarURL}
                                alt={"Avatar"}
                            />
                            <AvatarFallback className="rounded-lg">
                                CN
                            </AvatarFallback>
                        </Avatar>
                    </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent className="mx-2 w-[--radix-dropdown-menu-trigger-width] min-w-56 rounded-lg">
                    <DropdownMenuLabel className="p-0 font-normal">
                        <div className="flex items-center gap-2 px-1 py-1.5 text-left text-sm">
                            <Avatar className="size-8 rounded-full">
                                <AvatarImage
                                    src={avatarURL}
                                    alt="Avatar"
                                />
                                <AvatarFallback className="rounded-lg">
                                    CN
                                </AvatarFallback>
                            </Avatar>
                            <div className="grid flex-1 text-left text-sm leading-tight">
                                <span className="truncate font-semibold">
                                    Jeshwin Prince
                                </span>
                                <span className="truncate text-xs">
                                    @jprince2
                                </span>
                            </div>
                        </div>
                    </DropdownMenuLabel>
                    <DropdownMenuSeparator />
                    <DropdownMenuGroup>
                        
                        <Link href="/account">
                            <DropdownMenuItem>
                                <Settings2 />
                                Account
                            </DropdownMenuItem>
                        </Link>
                        <DropdownMenuItem
                            className="cursor-pointer"
                            onClick={()=>{}}
                        >
                            <LogOut />
                            Log Out
                        </DropdownMenuItem>
                    </DropdownMenuGroup>
                </DropdownMenuContent>
            </DropdownMenu>
        )
}
