import {NextRequest, NextResponse} from "next/server";

// 1. Specify protected and public routes
const protectedRoutes = ["/codespace", "/home"];
const publicRoutes = ["/register", "/login", "/"];

export default async function middleware(request: NextRequest) {
    const response = NextResponse.next();

    // 1. Check if the current route is protected or public
    const path = request.nextUrl.pathname;
    const isProtectedRoute = protectedRoutes.includes(path);
    const isPublicRoute = publicRoutes.includes(path);

    // 2. Check if the user is authenticated
    const authenticated = true

    console.log("Authenticated? ", authenticated);

    // 3. Redirect to /login if the user is not authenticated
    if (isProtectedRoute && !authenticated) {
        return NextResponse.redirect(new URL("/login", request.nextUrl));
    }

    // 4. Redirect to /codespace if the user is authenticated
    if (isPublicRoute && authenticated) {
        return NextResponse.redirect(new URL("/home", request.nextUrl));
    }

    return NextResponse.next();
}

// Routes Middleware should not run on
export const config = {
    matcher: ["/((?!api|_next/static|_next/image|.*\\.png$).*)"],
};
