import { NextRequest, NextResponse } from "next/server";

const protectedRoutes = ["/codespace", "/home", "/account", "/projects", "/people", "/docs", "/courses"];
const publicRoutes = ["/", "/auth/callback"];

export default async function middleware(request: NextRequest) {
  const response = NextResponse.next();

  // 1. Check if the current route is protected or public
  const path = request.nextUrl.pathname;
  const isProtectedRoute = protectedRoutes.some((p) => path === p || path.startsWith(p + "/"));
  const isPublicRoute = publicRoutes.some((p) => path === p || path.startsWith(p + "/"));

  // 2. Check if the user is authenticated
  const hasAuth = !!request.cookies.get("auth_token")?.value;

  // 3. Redirect to / if the user is not authenticated
  if (isProtectedRoute && !hasAuth) {
    return NextResponse.redirect(new URL("/", request.nextUrl));
  }

  // 4. Redirect to /home if the user is authenticated on a public route (except callback)
  if (isPublicRoute && hasAuth && path !== "/auth/callback") {
    return NextResponse.redirect(new URL("/home", request.nextUrl));
  }

  return response;
}

export const config = { matcher: ["/((?!api|_next/static|_next/image|.*\\.png$).*)"] };
