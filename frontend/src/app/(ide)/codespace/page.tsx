"use client";

import {useContext, useEffect, useMemo, useState} from "react";
import {io, Socket} from "socket.io-client";
import CloudShell from "@/components/codespace/cloudshell/cloudShell";
import CodeEditor from "@/components/codespace/codemirror/codeEditor";
import {useSearchParams} from "next/navigation";
import {ProjectProvider} from "@/components/codespace/projectContext";
import Navbar from "@/components/codespace/navbar/navbar";
import {
    Layman,
    LaymanContext,
    LaymanLayout,
    LaymanProvider,
    TabData,
} from "react-layman";
import {File, Home, Loader2, Terminal, Worm} from "lucide-react";
import FileExplorer from "@/components/codespace/directorytree/fileExplorer";
import {getAccessToken} from "@/lib/auth";
import {
    FileEntry,
    Scripts,
    getOrCreateProject,
    getProjectEnvironment,
    getProjectBySlug,
} from "@/lib/foundry";
import {fetchCourseDetail, fetchMe} from "@/lib/doorman";
import WelcomeTab from "@/components/codespace/welcomeTab";
import NewPaneTab from "@/components/codespace/newPaneTab";
import {ProjectStructureProvider} from "@/components/codespace/directorytree/projectStructureProvider";
import NullLayout from "@/components/codespace/nullLayout";
import {
    SerializedLayout,
    SerializedTab,
    layoutStorageKey,
    serializeLayout,
} from "@/lib/layoutStorage";

// Reconstruct a TabData from serialized form, injecting the correct icon
function deserializeTab({name, options}: SerializedTab): TabData {
    let icon: JSX.Element | undefined;
    if (options.type === "editor") icon = <Worm className="size-4" />;
    else if (options.type === "welcome") icon = <Home className="size-4" />;
    else if (name === "Shell") icon = <Terminal className="size-4" />;
    return new TabData(name, {...options, icon});
}

function deserializeLayout(data: SerializedLayout): LaymanLayout {
    if (!data) return undefined;
    if (data.kind === "window") {
        return {
            tabs: data.tabs.map(deserializeTab),
            selectedIndex: data.selectedIndex,
            viewPercent: data.viewPercent,
        };
    }
    return {
        direction: data.direction,
        viewPercent: data.viewPercent,
        children: data.children.map(deserializeLayout) as [
            LaymanLayout,
            LaymanLayout,
            ...LaymanLayout[],
        ],
    };
}

// Persists the layout to localStorage whenever it changes
function LayoutPersist({projectName}: {projectName: string}) {
    const {layout} = useContext(LaymanContext);

    useEffect(() => {
        if (!layout) return;
        try {
            localStorage.setItem(
                layoutStorageKey(projectName),
                JSON.stringify(serializeLayout(layout))
            );
        } catch {}
    }, [layout, projectName]);

    return null;
}

const defaultLayout = (): LaymanLayout => ({
    direction: "column",
    children: [
        {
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
                new TabData("Shell", {icon: <Terminal className="size-4" />}),
            ],
            selectedIndex: 0,
            viewPercent: 25,
        },
    ],
});

function buildLockedPaths(entries: FileEntry[], prefix = ""): Set<string> {
    const paths = new Set<string>();
    for (const entry of entries) {
        const fullPath = prefix ? `${prefix}/${entry.name}` : entry.name;
        if (entry.locked) {
            paths.add(fullPath);
            // Also add all descendants for locked directories
            if (entry.type === "folder" && entry.children) {
                for (const child of collectDescendants(
                    entry.children,
                    fullPath
                )) {
                    paths.add(child);
                }
            }
        } else if (entry.type === "folder" && entry.children) {
            for (const p of buildLockedPaths(entry.children, fullPath)) {
                paths.add(p);
            }
        }
    }
    return paths;
}

function collectDescendants(entries: FileEntry[], prefix: string): string[] {
    const result: string[] = [];
    for (const entry of entries) {
        const fullPath = `${prefix}/${entry.name}`;
        result.push(fullPath);
        if (entry.type === "folder" && entry.children) {
            result.push(...collectDescendants(entry.children, fullPath));
        }
    }
    return result;
}

export default function CodespacePage() {
    const searchParams = useSearchParams();

    const courseParam = searchParams.get("course");
    const assignmentParam = searchParams.get("assignment");
    const groupParam = searchParams.get("group");
    const directProjectName = searchParams.get("project");

    const [projectName, setProjectName] = useState<string | null>(null);
    const [provisionError, setProvisionError] = useState<string | null>(null);
    const [provisioning, setProvisioning] = useState(
        !!directProjectName || !!(courseParam && assignmentParam)
    );

    const [socket, setSocket] = useState<Socket>();
    const [showExplorer, setShowExplorer] = useState<boolean>(true);
    const [initialLayout, setInitialLayout] = useState<LaymanLayout>();
  
    const [envScripts, setEnvScripts] = useState<Scripts>(null);
    const [envFileStructure, setEnvFileStructure] = useState<FileEntry[]>([]);

    const [isInstructor, setIsInstructor] = useState(false);
  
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

    useEffect(() => {
        if (courseParam) {
            const courseId = parseInt(courseParam, 10);
            if (!isNaN(courseId)) {
                fetchCourseDetail(courseId)
                    .then((detail) => setIsInstructor(detail.is_teacher))
                    .catch(() => setIsInstructor(false));
            }
        } else {
            fetchMe()
                .then((user) => setIsInstructor(user.is_teacher))
                .catch(() => setIsInstructor(false));
        }
    }, [courseParam]);

    const hasTestScript = useMemo(() => !!envScripts?.entrypoint, [envScripts]);

    const lockedPaths = useMemo(
        () => buildLockedPaths(envFileStructure),
        [envFileStructure]
    );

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

        const racketeeerUrl =
            process.env.NEXT_PUBLIC_RACKETEER_URL ?? "http://localhost:3333";
        const newSocket = io(racketeeerUrl, {
            path: "/racketeer/socket.io", //! Comment out line for local testing!
            query: {project: projectName},
            auth: {token: getAccessToken()},
        });

        setSocket(newSocket);

        return () => {
            newSocket.disconnect();
        };
    }, [projectName]);

    // Fetch environment metadata for locked paths and test script info
    useEffect(() => {
        if (!projectName) return;
        getProjectEnvironment(projectName).then((env) => {
            if (!env) return;
            setEnvScripts(env.scripts);
            setEnvFileStructure(env.file_structure ?? []);
        });
    }, [projectName]);

    // Load saved layout from localStorage, falling back to default
    useEffect(() => {
        if (!projectName) return;
        try {
            const saved = localStorage.getItem(layoutStorageKey(projectName));
            if (saved) {
                const restored = deserializeLayout(JSON.parse(saved));
                if (restored) {
                    setInitialLayout(restored);
                    return;
                }
            }
        } catch {}
        setInitialLayout(defaultLayout());
    }, [projectName]);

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
        if (tab.options.terminalId) {
            return <CloudShell tabId={tab.options.terminalId as string} />;
        }
        if (tab.name === "Shell") {
            return <CloudShell tabId={tab.id} />;
        }
        return <NewPaneTab />;
    };

    const renderTab = (tab: TabData) => (
        <div className="flex space-x-2">
            {tab.options.icon ? (
                (tab.options.icon as JSX.Element)
            ) : (
                <File className="size-4" />
            )}
            <div>{tab.name}</div>
        </div>
    );

    return (
        <ProjectProvider
            projectName={projectName}
            socket={socket}
            isInstructor={isInstructor}
            hasTestScript={hasTestScript}
            lockedPaths={lockedPaths}
        >
            <ProjectStructureProvider>
                <LaymanProvider
                    initialLayout={initialLayout}
                    renderPane={renderPane}
                    renderTab={renderTab}
                    renderNull={<NullLayout />}
                    mutable
                    toolbarButtons={["splitBottom", "splitRight", "misc"]}
                >
                    <LayoutPersist projectName={projectName} />
                    <Navbar
                        showExplorer={showExplorer}
                        setShowExplorer={setShowExplorer}
                    />
                    <div className="relative h-[calc(100vh-48px)] w-screen flex">
                        <FileExplorer showExplorer={showExplorer} />
                        <div className="h-full w-full flex-1">
                            <Layman />
                        </div>
                    </div>
                </LaymanProvider>
            </ProjectStructureProvider>
        </ProjectProvider>
    );
}
