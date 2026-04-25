"use client";

import {useEffect, useState} from "react";
import {io, Socket} from "socket.io-client";
import CloudShell from "@/components/codespace/cloudshell/cloudShell";
import CodeEditor from "@/components/codespace/codemirror/codeEditor";
import {useSearchParams} from "next/navigation";
import {ProjectProvider} from "@/components/codespace/projectContext";
import Navbar from "@/components/codespace/navbar/navbar";
import {Layman, LaymanLayout, LaymanProvider, TabData} from "react-layman";
import {BedDouble, File, Home, Loader2, Terminal} from "lucide-react";
import FileExplorer from "@/components/codespace/directorytree/fileExplorer";
import {getAccessToken} from "@/lib/auth";
import {getOrCreateProject, getProjectBySlug} from "@/lib/foundry";
import WelcomeTab from "@/components/codespace/welcomeTab";

export default function CodespacePage() {
    const searchParams = useSearchParams();

    // Dynamic project provisioning via course+assignment params
    const courseParam = searchParams.get("course");
    const assignmentParam = searchParams.get("assignment");
    const groupParam = searchParams.get("group");

    // Fallback: direct ?project= param for backwards compat
    const directProjectName = searchParams.get("project");

    const [projectName, setProjectName] = useState<string | null>(null);
    const [provisionError, setProvisionError] = useState<string | null>(null);
    const [provisioning, setProvisioning] = useState(
        !!directProjectName || !!(courseParam && assignmentParam)
    );

    const [socket, setSocket] = useState<Socket>();
    const [showExplorer, setShowExplorer] = useState<boolean>(true);
    const [initialLayout, setInitialLayout] = useState<LaymanLayout>();

    // Resolve direct ?project=<slug> — authorize caller and ensure container is running
    useEffect(() => {
        if (!directProjectName) return;

        setProvisioning(true);
        setProvisionError(null);

        getProjectBySlug(directProjectName)
            .then((project) => {
                setProjectName(project.slug);
                setProvisioning(false);
            })
            .catch((err: unknown) => {
                setProvisionError(
                    err instanceof Error ? err.message : "Failed to open workspace"
                );
                setProvisioning(false);
            });
    }, [directProjectName]);

    // Provision project from course/assignment params
    useEffect(() => {
        if (directProjectName || !courseParam || !assignmentParam) return;

        const courseId = parseInt(courseParam, 10);
        const assignmentId = parseInt(assignmentParam, 10);
        const groupCanvasId = groupParam ? parseInt(groupParam, 10) : null;

        if (isNaN(courseId) || isNaN(assignmentId)) {
            setProvisionError("Invalid course or assignment ID");
            setProvisioning(false);
            return;
        }

        setProvisioning(true);
        setProvisionError(null);

        getOrCreateProject(courseId, assignmentId, groupCanvasId)
            .then((project) => {
                setProjectName(project.slug);
                setProvisioning(false);
            })
            .catch((err: unknown) => {
                setProvisionError(
                    err instanceof Error
                        ? err.message
                        : "Failed to provision workspace"
                );
                setProvisioning(false);
            });
    }, [courseParam, assignmentParam, groupParam, directProjectName]);

    // Connect socket once project name is known
    useEffect(() => {
        if (!projectName) return;

        const newSocket = io(`http://localhost:3333`, {
            query: {project: projectName},
            auth: {token: getAccessToken()},
        });

        setSocket(newSocket);

        return () => {
            newSocket.disconnect();
        };
    }, [projectName]);

    useEffect(() => {
        setInitialLayout({
            direction: "column",
            children: [
                {
                    // tabs: [
                    //     new TabData("main.py", {
                    //         type: "editor",
                    //         projectPath: "main.py",
                    //         icon: <Worm className="size-4" />,
                    //     }),
                    // ],
                    tabs: [
                        new TabData("Welcome", {
                            type: "welcome",
                            icon: <Home className="size-4" />,
                        }),
                    ],
                    selectedIndex: 0,
                    viewPercent: 75,
                },
                {
                    tabs: [
                        new TabData("Shell", {
                            icon: <Terminal className="size-4" />,
                        }),
                    ],
                    selectedIndex: 0,
                    viewPercent: 25,
                },
            ],
        });
    }, []);

    if (provisioning) {
        return (
            <div className="w-full h-screen flex flex-col items-center justify-center gap-3 text-muted-foreground">
                <Loader2 className="size-8 animate-spin" />
                <p className="text-sm">Provisioning your workspace…</p>
            </div>
        );
    }

    if (provisionError) {
        return (
            <div className="w-full h-screen flex flex-col items-center justify-center gap-3">
                <p className="text-destructive text-sm">{provisionError}</p>
                <button
                    className="text-xs underline text-muted-foreground"
                    onClick={() => window.location.reload()}
                >
                    Try again
                </button>
            </div>
        );
    }

    if (!socket || !projectName || !initialLayout) {
        return (
            <div className="w-full h-screen flex items-center justify-center text-muted-foreground">
                <Loader2 className="size-5 animate-spin mr-2" />
                <span className="text-sm">Connecting…</span>
            </div>
        );
    }

    const renderPane = (tab: TabData) => {
        if (tab.options.type === "editor") {
            return <CodeEditor filePath={tab.options.projectPath as string} />;
        }
        if (tab.options.type === "welcome") {
            return <WelcomeTab />;
        }
        if (tab.name === "Shell") {
            return <CloudShell tabId={tab.id} />;
        }
        return <div>Hai :3</div>;
    };

    const renderTab = (tab: TabData) => (
        <div className="flex space-x-2">
            {tab.options.icon ? (tab.options.icon as JSX.Element) : <File />}
            <div>{tab.name}</div>
        </div>
    );

    function NullLayout() {
        return (
            <div className="w-full h-full flex flex-col justify-center align-middle bg-muted">
                <BedDouble className="size-48" />
                <div className="m-4 text-4xl">Open a file to get started!</div>
            </div>
        );
    }

    return (
        <ProjectProvider projectName={projectName} socket={socket}>
            <Navbar
                showExplorer={showExplorer}
                setShowExplorer={setShowExplorer}
            />
            <LaymanProvider
                initialLayout={initialLayout}
                renderPane={renderPane}
                renderTab={renderTab}
                renderNull={<NullLayout />}
                mutable
                toolbarButtons={["splitBottom", "splitRight", "misc"]}
            >
                <div className="relative h-[calc(100vh-48px)] w-screen flex">
                    <FileExplorer showExplorer={showExplorer} />
                    <div className="h-full w-full flex-1">
                        <Layman />
                    </div>
                </div>
            </LaymanProvider>
        </ProjectProvider>
    );
}
