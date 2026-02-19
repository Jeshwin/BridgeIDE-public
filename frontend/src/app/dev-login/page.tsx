"use client";
import {useState} from "react";
import {Button} from "@/components/ui/button";
import {Checkbox} from "@/components/ui/checkbox";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {API} from "@/lib/api";

const IS_DEV_BYPASS = process.env.NEXT_PUBLIC_DEV_AUTH_BYPASS === "true";

export default function DevLoginPage() {
    const [email, setEmail] = useState("");
    const [displayName, setDisplayName] = useState("");
    const [userId, setUserId] = useState("");
    const [isTeacher, setIsTeacher] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    if (!IS_DEV_BYPASS) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-muted">
                <p className="text-muted-foreground">Not found.</p>
            </div>
        );
    }

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        if (!email.trim()) {
            setError("Email is required.");
            return;
        }
        setLoading(true);
        setError(null);
        const params = new URLSearchParams({email: email.trim()});
        if (displayName.trim()) params.set("display_name", displayName.trim());
        if (userId.trim()) params.set("user_id", userId.trim());
        if (isTeacher) params.set("is_teacher", "true");
        window.location.href = `${API.doorman}/auth/dev/login?${params.toString()}`;
    };

    return (
        <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
            <div className="w-full max-w-sm space-y-6">
                <div className="text-center">
                    <h1 className="text-2xl font-semibold tracking-tight">
                        Dev Login
                    </h1>
                    <p className="mt-1 text-sm text-muted-foreground">
                        Development bypass — not available in production.
                    </p>
                </div>
                <form onSubmit={handleSubmit} className="space-y-4">
                    <div className="space-y-1">
                        <Label htmlFor="email">Email</Label>
                        <Input
                            id="email"
                            type="email"
                            placeholder="alice@example.com"
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                            required
                        />
                    </div>
                    <div className="space-y-1">
                        <Label htmlFor="displayName">Display Name</Label>
                        <Input
                            id="displayName"
                            type="text"
                            placeholder="Alice Smith"
                            value={displayName}
                            onChange={(e) => setDisplayName(e.target.value)}
                        />
                    </div>
                    <div className="space-y-1">
                        <Label htmlFor="userId">
                            User ID{" "}
                            <span className="text-muted-foreground font-normal">
                                (optional UUID)
                            </span>
                        </Label>
                        <Input
                            id="userId"
                            type="text"
                            placeholder="auto-generated if blank"
                            value={userId}
                            onChange={(e) => setUserId(e.target.value)}
                        />
                    </div>
                    <div className="flex items-center gap-2">
                        <Checkbox
                            id="isTeacher"
                            checked={isTeacher}
                            onCheckedChange={(v) => setIsTeacher(v === true)}
                        />
                        <Label htmlFor="isTeacher" className="font-normal cursor-pointer">
                            Sign in as instructor
                        </Label>
                    </div>
                    {error && (
                        <p className="text-sm text-destructive">{error}</p>
                    )}
                    <Button type="submit" className="w-full" disabled={loading}>
                        {loading ? "Redirecting…" : "Sign In"}
                    </Button>
                </form>
                <p className="text-center text-xs text-muted-foreground">
                    <a href="/" className="hover:underline">
                        Back to landing page
                    </a>
                </p>
            </div>
        </div>
    );
}
