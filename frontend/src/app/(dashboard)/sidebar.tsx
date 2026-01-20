"use client";

import {
    BookOpen,
    Check,
    ChevronsUpDown,
    Feather,
    FileJson,
    Gauge,
    Home,
    PartyPopper,
    Plus,
    Users,
} from "lucide-react";

import NavUser from "@/components/dashboard/nav-user";
import {
    Sidebar,
    SidebarContent,
    SidebarFooter,
    SidebarHeader,
    SidebarRail,
    SidebarGroup,
    SidebarGroupLabel,
    SidebarMenu,
    SidebarMenuButton,
    SidebarMenuItem,
    useSidebar,
} from "@/components/ui/sidebar";
import Logo from "@/components/logo";
import Link from "next/link";
import CreateProjectButton from "@/components/dashboard/createproject";

const data = {
    navMain: [
        {
            title: "Home",
            url: "/home",
            icon: Home,
        },
        {
            title: "Projects",
            url: "/projects",
            icon: Feather,
        },
        {
            title: "People",
            url: "/people",
            icon: Users,
        }
    ]
};

export function AppSidebar({...props}: React.ComponentProps<typeof Sidebar>) {
    const {state: SidebarState} = useSidebar();

    return (
        <Sidebar collapsible="icon" {...props}>
            <SidebarHeader>
                <SidebarMenu>
                    <SidebarMenuItem>
                        <Link href="/">
                            <SidebarMenuButton
                                size="lg"
                                className={`${
                                    SidebarState === "expanded"
                                        ? "flex justify-center gap-0"
                                        : "pl-1"
                                }`}
                            >
                                <div>
                                    <Logo size={6} />
                                </div>
                                <span className="truncate font-mono text-xl leading-none">
                                    CodeNest
                                </span>
                            </SidebarMenuButton>
                        </Link>
                    </SidebarMenuItem>
                </SidebarMenu>
            </SidebarHeader>
            <SidebarContent>
                <SidebarGroup>
                    <SidebarMenu>
                        <SidebarMenuItem>
                            <CreateProjectButton
                                sidebar
                                SidebarState={SidebarState}
                            />
                        </SidebarMenuItem>
                    </SidebarMenu>
                </SidebarGroup>
                <SidebarGroup className="pt-0">
                    <SidebarMenu>
                        {data.navMain.map((item) => (
                            <Link href={item.url} key={item.title}>
                                <SidebarMenuItem>
                                    <SidebarMenuButton tooltip={item.title}>
                                        {item.icon && <item.icon />}
                                        <span>{item.title}</span>
                                    </SidebarMenuButton>
                                </SidebarMenuItem>
                            </Link>
                        ))}
                    </SidebarMenu>
                </SidebarGroup>
            </SidebarContent>
            <SidebarFooter>
                <NavUser />
            </SidebarFooter>
            <SidebarRail />
        </Sidebar>
    );
}
