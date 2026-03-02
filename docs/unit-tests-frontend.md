The BridgeIDE frontend is built with Next.js 13+ (App Router) and React. The components described below are candidates for unit and integration testing using a framework such as \texttt{Jest} with \texttt{React Testing Library} or \texttt{Vitest}. Because the frontend is still undergoing rapid UI iteration, these tests are documented as specifications rather than runnable code. Each section identifies the component under test, the key behaviors to verify, and the rationale for testing.

\subsubsection*{Test Plan 1: Auth Callback Page}

The auth callback page (\texttt{app/auth/callback/page.tsx}) handles the OAuth redirect from the Canvas LMS. It extracts the bearer token from the URL query parameters, stores it in the client-side token store, and redirects the user to the dashboard.

\begin{verbatim}
Tests:
  1. When URL contains a valid token parameter:
     - Calls setAccessToken(token)
     - Dispatches AUTH_TOKEN_SET_EVENT
     - Redirects to "/home"

  2. When URL is missing the token parameter:
     - Displays an error message
     - Does NOT call setAccessToken
     - Does NOT redirect

  3. While processing:
     - Displays "Signing you in..." loading state
\end{verbatim}

These tests matter because a failure in the callback page would lock every user out of the application after Canvas authentication.

\subsubsection*{Test Plan 2: Auth Middleware}

The Next.js middleware (\texttt{middleware.ts}) enforces authentication by checking for an \texttt{auth\_token} cookie on every request. It protects dashboard routes and redirects unauthenticated users to the landing page.

\begin{verbatim}
Tests:
  1. Unauthenticated user accessing protected route (/home, /codespace, etc.):
     - Redirected to "/"

  2. Authenticated user accessing public route (/):
     - Redirected to "/home"

  3. Authenticated user accessing /auth/callback:
     - NOT redirected (callback must complete)

  4. Unauthenticated user accessing /auth/callback:
     - NOT redirected (callback must receive token)
\end{verbatim}

Middleware correctness is critical because it is the single enforcement point for authentication across all frontend routes.

\subsubsection*{Test Plan 3: Dashboard Layout}

The dashboard layout wraps all authenticated pages and provides navigation, a sidebar, and user context.

\begin{verbatim}
Tests:
  1. Renders navigation links (Home, Projects, Courses, etc.)
  2. Displays current user information from auth context
  3. Sidebar collapses and expands correctly
  4. Active route is highlighted in navigation
\end{verbatim}

\subsubsection*{Test Plan 4: CreateEnvironment Component}

The CreateEnvironment component allows instructors to define programming environments with language selection, package lists, file structure, and run/build/test scripts.

\begin{verbatim}
Tests:
  1. Form validation:
     - Name field is required
     - Language selection is required
     - Language version is required
     - Submit button is disabled until required fields are filled

  2. Package management:
     - Can add packages with name and version
     - Can remove packages
     - "latest" is the default version

  3. File structure:
     - Can add folders and files to the workspace tree
     - Can upload workspace starter files

  4. API submission:
     - Submits multipart form data to POST /api/environments
     - Displays success message on 201 response
     - Displays error message on failure
\end{verbatim}

\subsubsection*{Test Plan 5: CreateProject Component}

The CreateProject component handles project creation when a student navigates to an assignment for the first time.

\begin{verbatim}
Tests:
  1. Calls GET /api/projects/me/{course_id}/{assignment_id} on mount
  2. Displays loading state while waiting for response
  3. On 201 (new project): navigates to codespace with project slug
  4. On 200 (existing project): navigates to codespace with project slug
  5. On 409 (building): displays "environment is building" message
  6. On 404 (no environment): displays appropriate error

Note: The handleSubmit function in this component is currently
incomplete and requires additional implementation before testing.
\end{verbatim}

\subsubsection*{Test Plan 6: CodeSpace Page}

The CodeSpace page (\texttt{app/(ide)/codespace/page.tsx}) is the main IDE interface. It establishes a Socket.IO connection to the Racketeer service and integrates the code editor, file explorer, and terminal.

\begin{verbatim}
Tests:
  1. Socket.IO connection:
     - Connects with auth token and project query parameter
     - Handles connection errors gracefully
     - Reconnects on disconnection

  2. File loading:
     - Emits openFile on file selection
     - Populates editor with returned document content
     - Tracks document version for collaboration

  3. Terminal integration:
     - Emits connectTerminal on terminal open
     - Sends terminalInput on keypress
     - Displays terminalOutput data
     - Handles terminal resize events

  4. Collaboration:
     - Sends pushUpdates on local edits
     - Applies pullUpdates from peers
     - Displays remote cursors from cursorUpdate events
\end{verbatim}

The CodeSpace page is the most complex frontend component and the primary user-facing surface of BridgeIDE. Its correct operation depends on the coordinated interaction of Socket.IO events, CodeMirror state, and terminal emulation.
