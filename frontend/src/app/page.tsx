"use client";

import {useEffect, useState} from "react";
import {useRouter} from "next/navigation";
import {Button} from "@/components/ui/button";
import {getAccessToken, getCanvasLoginUrl} from "@/lib/auth";
import Logo from "@/components/logo";

export default function LandingPage() {
    const router = useRouter();
    const [mounted, setMounted] = useState(false);
    const IS_DEV_BYPASS = process.env.NEXT_PUBLIC_DEV_AUTH_BYPASS === "true";

    useEffect(() => {
        setMounted(true);
    }, []);

    useEffect(() => {
        if (!mounted) return;
        if (getAccessToken()) router.replace("/home");
    }, [mounted, router]);

    if (!mounted) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-muted">
                <div className="animate-pulse text-muted-foreground">
                    Loading…
                </div>
            </div>
        );
    }

    return (
        <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
            <div className="w-full flex flex-col max-w-lg space-y-4 p-12 rounded-lg text-center bg-card">
                <div>
                    <div className="flex items-center justify-center gap-2 mx-4">
                        <div>
                            <Logo size={10} />
                        </div>
                        <span className="truncate font-mono text-4xl font-bold">
                            BridgeIDE
                        </span>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">
                        Sign in with Canvas to access your courses and projects.
                    </p>
                </div>
                <Button size="lg" variant="default">
                    <a href={getCanvasLoginUrl()}>Sign in with Canvas</a>
                </Button>
                {IS_DEV_BYPASS && (
                    <Button size="lg" variant="outline">
                        <a
                            href="/dev-login"
                            className="text-primary hover:underline"
                        >
                            Dev login (bypass)
                        </a>
                    </Button>
                )}
            </div>
        </div>
    );
}
