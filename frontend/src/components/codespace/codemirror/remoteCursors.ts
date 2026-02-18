import {
    StateEffect,
    StateField,
    Extension,
    RangeSetBuilder,
} from "@codemirror/state";
import {
    EditorView,
    Decoration,
    DecorationSet,
    WidgetType,
} from "@codemirror/view";

export interface RemoteCursor {
    user_id: string;
    display_name: string;
    color: string;
    anchor: number;
    head: number;
}

export const setCursorEffect = StateEffect.define<RemoteCursor>();
export const removeCursorEffect = StateEffect.define<{user_id: string}>();

class CursorWidget extends WidgetType {
    constructor(
        readonly color: string,
        readonly displayName: string
    ) {
        super();
    }

    eq(other: CursorWidget) {
        return this.color === other.color && this.displayName === other.displayName;
    }

    toDOM() {
        const wrap = document.createElement("span");
        wrap.className = "cm-remote-cursor";
        wrap.style.borderLeft = `2px solid ${this.color}`;
        wrap.style.position = "relative";
        wrap.style.marginLeft = "-1px";
        wrap.style.marginRight = "-1px";

        const label = document.createElement("span");
        label.className = "cm-remote-cursor-label";
        label.textContent = this.displayName;
        label.style.position = "absolute";
        label.style.bottom = "100%";
        label.style.left = "0";
        label.style.background = this.color;
        label.style.color = "#fff";
        label.style.fontSize = "10px";
        label.style.lineHeight = "1.4";
        label.style.padding = "0 3px";
        label.style.borderRadius = "2px";
        label.style.whiteSpace = "nowrap";
        label.style.pointerEvents = "none";
        label.style.zIndex = "10";
        wrap.appendChild(label);

        return wrap;
    }

    ignoreEvent() {
        return true;
    }
}

const selectionMark = (color: string) =>
    Decoration.mark({class: "cm-remote-selection", attributes: {style: `background: ${color}33`}});

function buildDecorations(cursors: Map<string, RemoteCursor>): DecorationSet {
    const widgets: {pos: number; decoration: Decoration}[] = [];
    const ranges: {from: number; to: number; decoration: Decoration}[] = [];

    for (const cursor of cursors.values()) {
        // Cursor widget at head
        widgets.push({
            pos: cursor.head,
            decoration: Decoration.widget({
                widget: new CursorWidget(cursor.color, cursor.display_name),
                side: 1,
            }),
        });

        // Selection highlight between anchor and head
        const from = Math.min(cursor.anchor, cursor.head);
        const to = Math.max(cursor.anchor, cursor.head);
        if (from !== to) {
            ranges.push({from, to, decoration: selectionMark(cursor.color)});
        }
    }

    // RangeSetBuilder requires sorted entries
    const all = [
        ...widgets.map((w) => ({from: w.pos, to: w.pos, decoration: w.decoration})),
        ...ranges.map((r) => ({from: r.from, to: r.to, decoration: r.decoration})),
    ].sort((a, b) => a.from - b.from || a.to - b.to);

    const builder = new RangeSetBuilder<Decoration>();
    for (const entry of all) {
        builder.add(entry.from, entry.to, entry.decoration);
    }
    return builder.finish();
}

const remoteCursorField = StateField.define<Map<string, RemoteCursor>>({
    create() {
        return new Map();
    },

    update(cursors, tr) {
        let next = cursors;

        for (const effect of tr.effects) {
            if (effect.is(setCursorEffect)) {
                next = new Map(next);
                next.set(effect.value.user_id, effect.value);
            } else if (effect.is(removeCursorEffect)) {
                if (next.has(effect.value.user_id)) {
                    next = new Map(next);
                    next.delete(effect.value.user_id);
                }
            }
        }

        // Remap cursor positions when the document changes
        if (tr.docChanged && next.size > 0) {
            next = new Map(
                [...next.entries()].map(([id, c]) => [
                    id,
                    {
                        ...c,
                        anchor: tr.changes.mapPos(c.anchor),
                        head: tr.changes.mapPos(c.head),
                    },
                ])
            );
        }

        return next;
    },

    provide(field) {
        return EditorView.decorations.from(field, buildDecorations);
    },
});

export function remoteCursors(): Extension {
    return remoteCursorField;
}
