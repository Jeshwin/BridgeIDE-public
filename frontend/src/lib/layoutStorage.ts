import {LaymanLayout} from "react-layman";

export type SerializedTab = {
    name: string;
    options: Record<string, unknown>;
};

export type SerializedWindow = {
    kind: "window";
    tabs: SerializedTab[];
    selectedIndex: number;
    viewPercent?: number;
};

export type SerializedNode = {
    kind: "node";
    direction: "row" | "column";
    viewPercent?: number;
    children: SerializedLayout[];
};

export type SerializedLayout = SerializedWindow | SerializedNode | null;

export function serializeLayout(layout: LaymanLayout): SerializedLayout {
    if (!layout) return null;
    if ("tabs" in layout) {
        return {
            kind: "window",
            selectedIndex: layout.selectedIndex ?? 0,
            viewPercent: layout.viewPercent,
            tabs: layout.tabs.map((tab) => ({
                name: tab.name,
                // Strip icon (JSX) — reconstructed on load
                options: Object.fromEntries(
                    Object.entries(tab.options).filter(([k]) => k !== "icon")
                ),
            })),
        };
    }
    return {
        kind: "node",
        direction: layout.direction,
        viewPercent: layout.viewPercent,
        children: layout.children.map(serializeLayout),
    };
}

export function layoutStorageKey(projectName: string) {
    return `bridgeide-layout-${projectName}`;
}
