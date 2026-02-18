"use client";

import {useEffect, useState} from "react";
import {useRouter} from "next/navigation";
import {Button} from "@/components/ui/button";
import {getAccessToken, getCanvasLoginUrl} from "@/lib/auth";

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
            <div className="w-full max-w-sm space-y-6 text-center">
                <div>
                    <h1 className="text-3xl font-semibold tracking-tight">
                        BridgeIDE
                    </h1>
                    <p className="mt-2 text-sm text-muted-foreground">
                        Sign in with Canvas to access your courses and projects.
                    </p>
                </div>
                <Button asChild size="lg" className="w-full">
                    <a href={getCanvasLoginUrl()}>Sign in with Canvas</a>
                </Button>
                {IS_DEV_BYPASS && (
                    <p className="text-sm text-muted-foreground">
                        <a
                            href="/dev-login"
                            className="text-primary hover:underline"
                        >
                            Dev login (bypass)
                        </a>
                    </p>
                )}
            </div>
        </div>
    );
}
