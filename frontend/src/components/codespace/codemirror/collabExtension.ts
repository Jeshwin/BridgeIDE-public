import {ChangeSet, Extension} from "@codemirror/state";
import {EditorView, ViewPlugin, ViewUpdate} from "@codemirror/view";
import {
    collab,
    getSyncedVersion,
    sendableUpdates,
    receiveUpdates,
    Update,
} from "@codemirror/collab";
import {Socket} from "socket.io-client";
import {setCursorEffect, removeCursorEffect} from "./remoteCursors";

class CollabPlugin {
    private pushing = false;
    private destroyed = false;

    private _onPullUpdates: (data: {
        file_path: string;
        version: number;
        updates: Array<{changes: any; clientID: string}>;
    }) => void;

    private _onCursorUpdate: (data: {
        file_path: string;
        user_id: string;
        display_name: string;
        color: string;
        anchor: number;
        head: number;
    }) => void;

    private _onRemoveCursor: (data: {user_id: string}) => void;

    constructor(
        private view: EditorView,
        private filePath: string,
        private socket: Socket,
        private onResync: () => void
    ) {
        this._onPullUpdates = (data) => {
            if (data.file_path !== this.filePath || this.destroyed) return;
            const updates: Update[] = data.updates.map((u) => ({
                changes: ChangeSet.fromJSON(u.changes),
                clientID: u.clientID ?? "peer",
            }));
            this.view.dispatch(receiveUpdates(this.view.state, updates));
        };

        this._onCursorUpdate = (data) => {
            if (data.file_path !== this.filePath || this.destroyed) return;
            this.view.dispatch({
                effects: setCursorEffect.of({
                    user_id: data.user_id,
                    display_name: data.display_name,
                    color: data.color,
                    anchor: data.anchor,
                    head: data.head,
                }),
            });
        };

        this._onRemoveCursor = (data) => {
            if (this.destroyed) return;
            this.view.dispatch({
                effects: removeCursorEffect.of({user_id: data.user_id}),
            });
        };

        socket.on("pullUpdates", this._onPullUpdates);
        socket.on("cursorUpdate", this._onCursorUpdate);
        socket.on("removeCursor", this._onRemoveCursor);
    }

    update(update: ViewUpdate) {
        if (update.docChanged) this.push();
        if (update.selectionSet) this.sendCursor();
    }

    private async push() {
        if (this.pushing || this.destroyed) return;
        const updates = sendableUpdates(this.view.state);
        if (!updates.length) return;

        this.pushing = true;
        const version = getSyncedVersion(this.view.state);

        const serialized = updates.map((u) => ({
            changes: u.changes.toJSON(),
            clientID: u.clientID,
        }));

        const result = await new Promise<{
            accepted: boolean;
            version?: number;
            updates?: any[];
            resync?: boolean;
        }>((resolve) =>
            this.socket.emit(
                "pushUpdates",
                this.filePath,
                version,
                serialized,
                resolve
            )
        );

        this.pushing = false;

        if (this.destroyed) return;

        if (!result.accepted && result.resync) {
            this.onResync();
            return;
        }

        if (!result.accepted && result.updates?.length) {
            const missed: Update[] = result.updates.map((u: any) => ({
                changes: ChangeSet.fromJSON(u.changes),
                clientID: u.clientID ?? "server",
            }));
            this.view.dispatch(receiveUpdates(this.view.state, missed));
            setTimeout(() => this.push(), 0);
            return;
        }

        if (sendableUpdates(this.view.state).length) {
            setTimeout(() => this.push(), 100);
        }
    }

    private sendCursor() {
        const sel = this.view.state.selection.main;
        this.socket.emit(
            "cursorUpdate",
            this.filePath,
            sel.anchor,
            sel.head
        );
    }

    destroy() {
        this.destroyed = true;
        this.socket.off("pullUpdates", this._onPullUpdates);
        this.socket.off("cursorUpdate", this._onCursorUpdate);
        this.socket.off("removeCursor", this._onRemoveCursor);
    }
}

export function collabExtension(
    filePath: string,
    startVersion: number,
    socket: Socket,
    onResync: () => void
): Extension {
    const plugin = ViewPlugin.fromClass(
        class extends CollabPlugin {
            constructor(view: EditorView) {
                super(view, filePath, socket, onResync);
            }
        }
    );
    return [collab({startVersion}), plugin];
}
