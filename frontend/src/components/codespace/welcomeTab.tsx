import {
    FolderOpen,
    MousePointer2,
    SplitSquareVertical,
    Terminal,
} from "lucide-react";

const tips = [
    {
        icon: FolderOpen,
        heading: "Open a file",
        body: "Double-click any file in the explorer on the left to open it in the editor.",
    },
    {
        icon: MousePointer2,
        heading: "Edit your code",
        body: "Click a file's tab to bring it into focus. Changes are saved automatically as you type.",
    },
    {
        icon: Terminal,
        heading: "Run code",
        body: "Use the terminal panel at the bottom to run commands. Type a command and press Enter.",
    },
    {
        icon: SplitSquareVertical,
        heading: "Split panes",
        body: 'Use the "Split Bottom" or "Split Right" buttons in the toolbar to open multiple files side by side.',
    },
];

export default function WelcomeTab() {
    return (
        <div className="w-full h-full flex flex-col items-center justify-center bg-background px-8 gap-10">
            <div className="text-center">
                <h1 className="text-2xl font-semibold tracking-tight">
                    Welcome to BridgeIDE
                </h1>
                <p className="text-sm text-muted-foreground mt-1">
                    Here&apos;s how to get started with your workspace.
                </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 max-w-2xl w-full">
                {tips.map(({icon: Icon, heading, body}) => (
                    <div
                        key={heading}
                        className="flex gap-4 rounded-lg border bg-accent p-4"
                    >
                        <Icon className="size-5 mt-0.5 shrink-0 text-muted-foreground" />
                        <div>
                            <p className="text-sm font-medium">{heading}</p>
                            <p className="text-xs text-muted-foreground mt-0.5 leading-relaxed">
                                {body}
                            </p>
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}
