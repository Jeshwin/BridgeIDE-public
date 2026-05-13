import {Extension} from "@codemirror/state";
import {EditorState} from "@codemirror/state";
import {Socket} from "socket.io-client";
import * as Y from "yjs";
import {yCollab} from "y-codemirror.next";
import {Awareness} from "y-protocols/awareness";
import {setCursorEffect, removeCursorEffect} from "./remoteCursors";
import {EditorView} from "@codemirror/view";

export function collabExtension(
    filePath: string,
    initialDoc: Uint8Array,
    socket: Socket,
    userId: string,
    displayName: string,
    color: string,
    isReadOnly: boolean,
    view?: EditorView
): Extension {
    const ydoc = new Y.Doc();
    const ytext = ydoc.getText("content");
    const awareness = new Awareness(ydoc);

    Y.applyUpdate(ydoc, initialDoc, "remote");

    awareness.setLocalStateField("user", {id: userId, name: displayName, color});

    // Receive Yjs updates from server → apply locally (origin="remote" prevents echo)
    const onYjsUpdate = (data: {file_path: string; update: number[]}) => {
        if (data.file_path !== filePath) return;
        Y.applyUpdate(ydoc, new Uint8Array(data.update), "remote");
    };

    // Receive awareness state from peers
    const onYjsAwareness = (data: {
        file_path: string;
        client_id: string;
        state: {cursor?: {anchor: number; head: number}};
    }) => {
        if (data.file_path !== filePath || !view) return;
        if (data.state?.cursor) {
            view.dispatch({
                effects: setCursorEffect.of({
                    user_id: data.client_id,
                    display_name: data.client_id,
                    color: "#888",
                    anchor: data.state.cursor.anchor,
                    head: data.state.cursor.head,
                }),
            });
        }
    };

    const onYjsAwarenessRemove = (data: {file_path: string; client_id: string}) => {
        if (data.file_path !== filePath || !view) return;
        view.dispatch({effects: removeCursorEffect.of({user_id: data.client_id})});
    };

    socket.on("yjs-update", onYjsUpdate);
    socket.on("yjs-awareness", onYjsAwareness);
    socket.on("yjs-awareness-remove", onYjsAwarenessRemove);

    // Send local Yjs updates to server
    ydoc.on("update", (update: Uint8Array, origin: unknown) => {
        if (origin === "remote") return;
        socket.emit("yjs_update", filePath, Array.from(update));
    });

    // Send cursor awareness on selection change
    awareness.on("change", () => {
        if (!view) return;
        const sel = view.state.selection.main;
        socket.emit("yjs_awareness", filePath, {
            cursor: {anchor: sel.anchor, head: sel.head},
        });
    });

    const extensions: Extension[] = [yCollab(ytext, awareness)];

    if (isReadOnly) {
        extensions.push(EditorState.readOnly.of(true));
    }

    // Cleanup on extension destruction — attach listeners to the ydoc so they
    // can be removed when the editor unmounts via a custom ViewPlugin if needed.
    // For now, callers should call collabCleanup() on unmount.
    (ydoc as any)._bridgeCleanup = () => {
        socket.off("yjs-update", onYjsUpdate);
        socket.off("yjs-awareness", onYjsAwareness);
        socket.off("yjs-awareness-remove", onYjsAwarenessRemove);
        ydoc.destroy();
    };

    return extensions;
}
