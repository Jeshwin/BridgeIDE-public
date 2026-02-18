import {Suspense} from "react";
import "./ide-theme.css";

export default function IDELayout({children}: {children: React.ReactNode}) {
    return (
        <div className="w-screen overflow-hidden h-screen bg-muted">
            <Suspense>{children}</Suspense>
        </div>
    );
}
