# Dev-Only Auth Bypass

## Context

Testing the live share feature requires multiple concurrent authenticated users. The current Canvas OAuth flow makes this painful — every test user needs a real Canvas account. This plan adds a dev-only bypass that lets a developer enter user data (email, display name, optional user_id) into a simple form and receive a real, signed JWT — going through the identical callback path as Canvas auth. Production code is never touched; everything is gated behind an env var.

**Affected containers:** `doorman`, `frontend` only. `racketeer` is untouched (it validates the JWT, which is real).

---

## Changes

### 1. `doorman/config.py` — Add the bypass flag

Add one optional field to `Settings` (after `doorman_cors_origins`). `pydantic-settings` auto-maps `DEV_AUTH_BYPASS=true` → `dev_auth_bypass = True`.

```python
# Dev-only flag — never set in production
dev_auth_bypass: bool = False
```

---

### 2. `doorman/db.py` — Add `get_or_create_user_by_email()`

Mirror the pattern of the existing `get_or_create_user_by_canvas()` but match on `email` instead of `canvas_id`. `canvas_id` and `canvas_refresh_token` stay `None`.

```python
async def get_or_create_user_by_email(
    email: str,
    display_name: str,
    user_id: UUID | None = None,
) -> dict:
    async with _session_factory() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user:
            user.display_name = display_name or user.display_name
            await session.commit()
            await session.refresh(user)
            return user.to_dict()

        username_base = email.split("@")[0].replace(".", "_")[:90] or "devuser"
        for suffix in range(1000):
            username = username_base if suffix == 0 else f"{username_base}{suffix}"
            new_user = User(
                email=email,
                username=username,
                display_name=display_name or email.split("@")[0],
                avatar_url=None,
                canvas_id=None,
                canvas_refresh_token=None,
            )
            if user_id is not None:
                new_user.id = user_id
            session.add(new_user)
            try:
                await session.commit()
                await session.refresh(new_user)
                return new_user.to_dict()
            except IntegrityError:
                await session.rollback()
                user_id = None
                continue
        raise ValueError("Could not generate unique username for dev user")
```

---

### 3. `doorman/main.py` — Add `/auth/dev/login` handler

**Import addition** (alongside existing db imports):
```python
from db import (
    clear_user_refresh_token,
    get_or_create_user_by_canvas,
    get_or_create_user_by_email,   # new
    get_user_by_id,
    get_user_refresh_token,
)
```

**New handler** — insert after `auth_canvas_callback`, before `me`:
```python
async def auth_dev_login(request: web.Request) -> web.Response:
    if not settings.dev_auth_bypass:
        raise web.HTTPNotFound()

    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:
            raise web.HTTPBadRequest(text="Invalid JSON body")
        email = body.get("email", "").strip()
        display_name = body.get("display_name", "").strip()
        user_id_str = body.get("user_id", "").strip()
    else:
        email = request.query.get("email", "").strip()
        display_name = request.query.get("display_name", "").strip()
        user_id_str = request.query.get("user_id", "").strip()

    if not email:
        raise web.HTTPBadRequest(text="email is required")
    if not display_name:
        display_name = email.split("@")[0]

    user_id: UUID | None = None
    if user_id_str:
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            raise web.HTTPBadRequest(text="user_id must be a valid UUID")

    user = await get_or_create_user_by_email(
        email=email, display_name=display_name, user_id=user_id
    )
    jwt_token = create_token(user_id=UUID(user["id"]), email=user["email"])
    return web.HTTPFound(
        location=f"{settings.frontend_url}/auth/callback?token={jwt_token}"
    )
```

**Route registration** — in `create_app()`, after the canvas routes:
```python
app.router.add_get("/auth/dev/login", auth_dev_login)
app.router.add_post("/auth/dev/login", auth_dev_login)
```

**Note:** No `bid_uid` cookie is set (unlike `_redirect_with_cookie`). Dev users have no Canvas refresh token, so setting `bid_uid` would cause the silent re-login logic in `auth_canvas_start` to break.

---

### 4. `frontend/src/app/page.tsx` — Add conditional dev login link

Add the `IS_DEV_BYPASS` constant and a conditional link below the Canvas button. The rest of the file is unchanged.

```tsx
const IS_DEV_BYPASS = process.env.NEXT_PUBLIC_DEV_AUTH_BYPASS === "true";

// Inside the JSX return, after the Canvas <Button>:
{IS_DEV_BYPASS && (
  <p className="text-sm text-muted-foreground">
    <a href="/dev-login" className="text-primary hover:underline">
      Dev login (bypass)
    </a>
  </p>
)}
```

---

### 5. `frontend/src/app/dev-login/page.tsx` — New dev login page (CREATE)

A `"use client"` form that builds a GET URL to `/api/doorman/auth/dev/login` and navigates via `window.location.href` (required because doorman returns a 302 redirect that `fetch` can't follow cross-origin).

Uses the existing shadcn/ui `Button`, `Input`, `Label` components. Fields: **Email** (required), **Display Name**, **User ID** (optional UUID).

When `NEXT_PUBLIC_DEV_AUTH_BYPASS` is not set, the page renders "Not found." — the route always exists at the Next.js level but shows nothing useful.

```tsx
"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { API } from "@/lib/api";

const IS_DEV_BYPASS = process.env.NEXT_PUBLIC_DEV_AUTH_BYPASS === "true";

export default function DevLoginPage() {
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [userId, setUserId] = useState("");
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
    if (!email.trim()) { setError("Email is required."); return; }
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ email: email.trim() });
    if (displayName.trim()) params.set("display_name", displayName.trim());
    if (userId.trim()) params.set("user_id", userId.trim());
    window.location.href = `${API.doorman}/auth/dev/login?${params.toString()}`;
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-muted p-6">
      <div className="w-full max-w-sm space-y-6">
        <div className="text-center">
          <h1 className="text-2xl font-semibold tracking-tight">Dev Login</h1>
          <p className="mt-1 text-sm text-muted-foreground">Development bypass — not available in production.</p>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" placeholder="alice@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="space-y-1">
            <Label htmlFor="displayName">Display Name</Label>
            <Input id="displayName" type="text" placeholder="Alice Smith" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="userId">User ID <span className="text-muted-foreground font-normal">(optional UUID)</span></Label>
            <Input id="userId" type="text" placeholder="auto-generated if blank" value={userId} onChange={(e) => setUserId(e.target.value)} />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Redirecting…" : "Sign In"}
          </Button>
        </form>
        <p className="text-center text-xs text-muted-foreground">
          <a href="/" className="hover:underline">Back to landing page</a>
        </p>
      </div>
    </div>
  );
}
```

**Middleware note:** `/dev-login` is not in `protectedRoutes` or `publicRoutes` in `frontend/src/middleware.ts` — it falls through without any redirect, so no middleware change is needed.

---

### 6. `docker-compose.dev.yml` — New override file (CREATE)

```yaml
# docker-compose.dev.yml
# Development override — enables the dev auth bypass.
# Usage: docker compose -f docker-compose.yml -f docker-compose.dev.yml up
# WARNING: Never use this in production.

services:
  doorman:
    environment:
      - DEV_AUTH_BYPASS=true

  frontend:
    environment:
      - NEXT_PUBLIC_DEV_AUTH_BYPASS=true
```

Docker Compose appends env vars from overrides, so existing vars in `docker-compose.yml` are preserved.

**Hot-reload note:** If running the frontend outside Docker with `npm run dev`, also add `NEXT_PUBLIC_DEV_AUTH_BYPASS=true` to `frontend/.env.local`.

---

## File Summary

| File | Action |
|---|---|
| `doorman/config.py` | Modify — add `dev_auth_bypass: bool = False` |
| `doorman/db.py` | Modify — add `get_or_create_user_by_email()` |
| `doorman/main.py` | Modify — add `auth_dev_login()` handler + 2 routes + import |
| `frontend/src/app/page.tsx` | Modify — add `IS_DEV_BYPASS` const + conditional link |
| `frontend/src/app/dev-login/page.tsx` | Create — dev login form page |
| `docker-compose.dev.yml` | Create — compose override |

---

## Testing Multiple Concurrent Users (Live Share)

Open each user in a separate browser profile or incognito window:

1. Browser A → `/dev-login` → `email=alice@test.com`, `display_name=Alice` → JWT stored, navigate to `/home`
2. Browser B → `/dev-login` → `email=bob@test.com`, `display_name=Bob` → different UUID, distinct JWT
3. Both connect to racketeer WebSocket with different `sub` claims → treated as distinct users

Calling `/auth/dev/login?email=alice@test.com` again returns the same UUID (idempotent by email).

---

## Security Properties

- **Flag off = 404.** `if not settings.dev_auth_bypass: raise web.HTTPNotFound()` — route behaves identically to non-existent when flag is unset.
- **JWT is fully real.** Racketeer's `decode_token()` still runs; it just validates a legitimately signed token for a user with no Canvas credentials.
- **Production docker-compose.yml is never touched.** The override file is opt-in only.
- **Frontend dead code.** `IS_DEV_BYPASS` evaluates to `false` in production builds; the dev link and page content never appear in rendered HTML.
