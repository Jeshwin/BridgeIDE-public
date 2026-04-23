"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { setAccessToken, AUTH_TOKEN_SET_EVENT } from "@/lib/auth";

function AuthCallback() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = searchParams.get("token");
    if (!token) {
      setError("Missing token");
      return;
    }
    setAccessToken(token);
    window.dispatchEvent(new CustomEvent(AUTH_TOKEN_SET_EVENT));
    router.replace("/home");
  }, [searchParams, router]);

  if (error) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
        <p className="text-destructive">{error}</p>
        <a href="/" className="mt-4 text-sm text-primary hover:underline">
          Back
        </a>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
      <div className="animate-pulse text-muted-foreground">Signing you in…</div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
          <div className="animate-pulse text-muted-foreground">Signing you in…</div>
        </div>
      }
    >
      <AuthCallback />
    </Suspense>
  );
}
