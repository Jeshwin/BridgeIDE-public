import {Suspense} from "react";
import TopBar from "@/components/dashboard/topbar";

export default function DashboardLayout({
    children,
}: {
    children: React.ReactNode;
}) {
    return (
        <div className="min-h-screen bg-muted">
            <TopBar />
            <Suspense>
                <div className="container px-10 mx-auto flex flex-col gap-8 pt-6">
                    {children}
                </div>
            </Suspense>
        </div>
    );
}
