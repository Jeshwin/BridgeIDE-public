"use client";

import {useEffect, useRef, useContext} from "react";
import {EditorView} from "@codemirror/view";
import {EditorState, Compartment} from "@codemirror/state";
import {loadLanguageForFile} from "./languageLoader";
import {basicSetup} from "@uiw/codemirror-extensions-basic-setup";

import {myDarkTheme, myLightTheme} from "./themes";
import {ProjectContext} from "../projectContext";
import {collabExtension} from "./collabExtension";
import {remoteCursors} from "./remoteCursors";
import {useUser} from "@/hooks/use-user";

export default function CodeEditor({filePath}: {filePath: string}) {
    const {socket, isInstructor, lockedPaths} = useContext(ProjectContext);
    const {user} = useUser();
    const containerRef = useRef<HTMLDivElement>(null);
    const viewRef = useRef<EditorView | null>(null);
    const themeCompartment = useRef(new Compartment());
    const languageCompartment = useRef(new Compartment());

    // Theme switching via compartment reconfigure
    useEffect(() => {
        const handleThemeChange = (event: Event) => {
            const newTheme = (event as CustomEvent).detail as string;
            if (viewRef.current) {
                viewRef.current.dispatch({
                    effects: themeCompartment.current.reconfigure(
                        newTheme === "dark" ? myDarkTheme : myLightTheme
                    ),
                });
            }
        };
        window.addEventListener("themechange", handleThemeChange);
        return () => window.removeEventListener("themechange", handleThemeChange);
    }, []);

    // Editor lifecycle: openFile → wait for yjs-init → create EditorView
    useEffect(() => {
        if (!socket || !containerRef.current) return;

        let cancelled = false;
        let view: EditorView | null = null;

        const isReadOnly = lockedPaths.has(filePath) && !isInstructor;
        const userId = user?.id ?? "anonymous";
        const displayName = user?.display_name ?? user?.username ?? userId;
        const color = "#" + ((parseInt(userId, 36) >>> 0) & 0xffffff).toString(16).padStart(6, "0");

        const handleYjsInit = (data: {file_path: string; doc: number[]}) => {
            if (data.file_path !== filePath || cancelled || !containerRef.current) return;

            const initialDoc = new Uint8Array(data.doc);
            const initialTheme =
                document.documentElement.getAttribute("data-theme") ?? "light";

            const ext = collabExtension(
                filePath,
                initialDoc,
                socket,
                userId,
                displayName,
                color,
                isReadOnly,
            );

            const state = EditorState.create({
                extensions: [
                    basicSetup(),
                    languageCompartment.current.of([]),
                    themeCompartment.current.of(
                        initialTheme === "dark" ? myDarkTheme : myLightTheme
                    ),
                    ext,
                    remoteCursors(),
                    EditorView.theme({
                        "&": {height: "100%"},
                        ".cm-scroller": {overflow: "auto"},
                    }),
                ],
            });

            view = new EditorView({state, parent: containerRef.current});
            viewRef.current = view;

            loadLanguageForFile(filePath).then((langExt) => {
                if (!cancelled && viewRef.current) {
                    viewRef.current.dispatch({
                        effects: languageCompartment.current.reconfigure(langExt ?? []),
                    });
                }
            });
        };

        socket.on("yjs-init", handleYjsInit);
        socket.emit("openFile", filePath);

        return () => {
            cancelled = true;
            socket.off("yjs-init", handleYjsInit);
            if (viewRef.current) {
                // Run cleanup hook if registered by collabExtension
                const ydoc = (viewRef.current as any)._ydoc;
                if (ydoc?._bridgeCleanup) ydoc._bridgeCleanup();
                viewRef.current.destroy();
                viewRef.current = null;
            }
        };
    }, [filePath, socket, isInstructor, lockedPaths, user]);

    return <div ref={containerRef} className="h-full overflow-hidden" />;
}
