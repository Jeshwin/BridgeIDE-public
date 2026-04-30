"use client";

import {useEffect, useRef, useContext, useState} from "react";
import {EditorView} from "@codemirror/view";
import {EditorState, Compartment} from "@codemirror/state";
import {loadLanguageForFile} from "./languageLoader";
import {basicSetup} from "@uiw/codemirror-extensions-basic-setup";

import {myDarkTheme, myLightTheme} from "./themes";
import {ProjectContext} from "../projectContext";
import {collabExtension} from "./collabExtension";
import {remoteCursors} from "./remoteCursors";

export default function CodeEditor({filePath}: {filePath: string}) {
    const {socket} = useContext(ProjectContext);
    const containerRef = useRef<HTMLDivElement>(null);
    const viewRef = useRef<EditorView | null>(null);
    const themeCompartment = useRef(new Compartment());
    const languageCompartment = useRef(new Compartment());
    const [fileError, setFileError] = useState<string>();
    const [resyncCount, setResyncCount] = useState(0);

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
        return () =>
            window.removeEventListener("themechange", handleThemeChange);
    }, []);

    // Editor lifecycle: openFile → create EditorView → destroy on cleanup.
    // resyncCount is bumped by the collab plugin when the server reports the
    // client's view has diverged, forcing a full reload.
    useEffect(() => {
        if (!socket || !containerRef.current) return;

        let cancelled = false;

        socket.emit(
            "openFile",
            filePath,
            (
                response:
                    | {
                          version: number;
                          doc: string;
                          cursors: Record<string, any>;
                      }
                    | {error: string}
            ) => {
                if (cancelled || !containerRef.current) return;

                if ("error" in response) {
                    setFileError(response.error);
                    return;
                }

                const {version, doc} = response;
                const initialTheme =
                    document.documentElement.getAttribute("data-theme") ??
                    "light";

                const state = EditorState.create({
                    doc,
                    extensions: [
                        basicSetup(),
                        languageCompartment.current.of([]),
                        themeCompartment.current.of(
                            initialTheme === "dark" ? myDarkTheme : myLightTheme
                        ),
                        collabExtension(filePath, version, socket, () =>
                            setResyncCount((n) => n + 1)
                        ),
                        remoteCursors(),
                        EditorView.theme({
                            "&": {height: "100%"},
                            ".cm-scroller": {overflow: "auto"},
                        }),
                    ],
                });

                if (viewRef.current) {
                    viewRef.current.destroy();
                }
                const view = new EditorView({
                    state,
                    parent: containerRef.current,
                });
                viewRef.current = view;

                // Load language for syntax highlighting
                loadLanguageForFile(filePath).then((langExt) => {
                    if (!cancelled && viewRef.current) {
                        viewRef.current.dispatch({
                            effects: languageCompartment.current.reconfigure(
                                langExt ?? []
                            ),
                        });
                    }
                });
            }
        );

        return () => {
            cancelled = true;
            if (viewRef.current) {
                viewRef.current.destroy();
                viewRef.current = null;
            }
        };
    }, [filePath, socket, resyncCount]);

    if (fileError) {
        return (
            <div className="bg-destructive text-destructive-foreground grid place-content-center text-center">
                {fileError}
            </div>
        );
    }

    return <div ref={containerRef} className="h-full overflow-hidden" />;
}
