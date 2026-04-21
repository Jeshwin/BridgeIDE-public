# Canvas API Reference

This document describes the Canvas LMS API endpoints used by BridgeIDE, including authentication, endpoint details, key response fields, and usage patterns.

---

## Overview

BridgeIDE integrates with the Canvas LMS REST API to fetch course, student, group, and assignment data. All requests are **read-only** (GET only) and authenticated via OAuth 2.0 Bearer tokens.

- **Base URL:** Configurable via `CANVAS_BASE_URL` env var (e.g., `https://canvas.instructure.com`)
- **API Version:** `/api/v1/`
- **HTTP Client:** `httpx` (async) — see [`doorman/canvas_client.py`](../doorman/canvas_client.py)
- **Authentication:** OAuth 2.0 with Bearer tokens

---

## Authentication

### OAuth 2.0 Flow

BridgeIDE uses the Canvas OAuth 2.0 authorization code flow.

| Step | Endpoint | Description |
|------|----------|-------------|
| 1. Redirect user | `GET /login/oauth2/auth` | Redirects user to Canvas login with `client_id`, `redirect_uri`, and `scope` |
| 2. Exchange code | `POST /login/oauth2/token` | Exchanges authorization code for access + refresh tokens |
| 3. Refresh token | `POST /login/oauth2/token` | Uses refresh token to obtain a new access token |

All subsequent API requests include:
```
Authorization: Bearer {access_token}
```

### Token Storage

- **Access tokens** are held in memory during a session.
- **Refresh tokens** are stored in the database, encrypted with Fernet (symmetric encryption) before persistence. See [`doorman/models.py`](../doorman/models.py) and [`doorman/db.py`](../doorman/db.py).

### OAuth Scopes

The following scopes are requested during authorization (defined in [`doorman/config.py`](../doorman/config.py)):

```
url:GET|/api/v1/users/:id
url:GET|/api/v1/courses
url:GET|/api/v1/courses/:id
url:GET|/api/v1/users/:user_id/courses
url:GET|/api/v1/courses/:course_id/enrollments
url:GET|/api/v1/users/:user_id/enrollments
url:GET|/api/v1/courses/:course_id/users
url:GET|/api/v1/courses/:course_id/assignments
url:GET|/api/v1/courses/:course_id/assignments/:id
url:GET|/api/v1/courses/:course_id/assignments/:assignment_id/overrides
url:GET|/api/v1/courses/:course_id/group_categories
url:GET|/api/v1/group_categories/:group_category_id/groups
url:GET|/api/v1/courses/:course_id/groups
url:GET|/api/v1/users/self/groups
url:GET|/api/v1/groups/:group_id/users
```

---

## Configuration

All Canvas settings are loaded from environment variables via Pydantic `BaseSettings` in [`doorman/config.py`](../doorman/config.py):

| Variable | Description |
|----------|-------------|
| `CANVAS_BASE_URL` | Base URL for the Canvas instance (e.g., `https://canvas.instructure.com`) |
| `CANVAS_CLIENT_ID` | OAuth application client ID |
| `CANVAS_CLIENT_SECRET` | OAuth application client secret |
| `CANVAS_REDIRECT_URI` | Callback URL after Canvas authorization |

---

## Endpoints

### Users

#### Get Current User
```
GET /api/v1/users/self
```
Returns the authenticated user's Canvas profile.

**Key response fields:**
| Field | Type | Description |
|-------|------|-------------|
| `id` | int | Canvas user ID |
| `name` | string | Display name |
| `primary_email` | string | Primary email address |
| `login_id` | string | Login username (often email) |
| `avatar_url` | string | Profile picture URL |

---

#### Get User by ID
```
GET /api/v1/users/:id
```
Returns a Canvas user profile by ID.

---

### Courses

#### List User's Courses
```
GET /api/v1/courses
GET /api/v1/users/:user_id/courses
```
Returns all courses for the authenticated user or a specified user.

**Key response fields:**
| Field | Type | Description |
|-------|------|-------------|
| `id` | int | Canvas course ID |
| `name` | string | Course name |
| `course_code` | string | Short course code |

---

#### Get Course Details
```
GET /api/v1/courses/:course_id
```
Returns details for a single course.

---

### Enrollments

#### List Course Enrollments
```
GET /api/v1/courses/:course_id/enrollments
```
Returns all enrollments for a course. Used to determine roles (Student, Teacher, TA) and group membership.

**Query parameters used:**
- `include[]=group_ids` — includes the user's group IDs
- `include[]=avatar_url` — includes user avatar URLs

**Key response fields:**
| Field | Type | Description |
|-------|------|-------------|
| `user_id` | int | Canvas user ID |
| `type` | string | Enrollment type (e.g., `StudentEnrollment`, `TeacherEnrollment`, `TaEnrollment`) |
| `role` | string | Role label |
| `group_ids` | int[] | IDs of groups the user belongs to (when included) |

---

#### List User's Enrollments
```
GET /api/v1/users/:user_id/enrollments
```
Returns all enrollments for a specific user across courses.

---

#### List Course Users
```
GET /api/v1/courses/:course_id/users
```
Returns all users enrolled in a course.

---

### Assignments

#### List Course Assignments
```
GET /api/v1/courses/:course_id/assignments
```
Returns all assignments for a course.

**Key response fields:**
| Field | Type | Description |
|-------|------|-------------|
| `id` | int | Canvas assignment ID |
| `name` | string | Assignment name |
| `due_at` | string | Due date in ISO 8601 format with `Z` suffix (UTC) |
| `group_category_id` | int \| null | Associated group category (if group assignment) |

**Date parsing note:** Canvas returns `due_at` as ISO 8601 with a `Z` suffix. Parse with:
```python
datetime.fromisoformat(due_at_str.replace("Z", "+00:00"))
```
See [`cerberus/services/due_date_monitor.py`](../cerberus/services/due_date_monitor.py).

---

#### Get Assignment Details
```
GET /api/v1/courses/:course_id/assignments/:assignment_id
```
Returns details for a single assignment. Used by the due date monitor in Cerberus.

---

#### Get Assignment Overrides
```
GET /api/v1/courses/:course_id/assignments/:assignment_id/overrides
```
Returns due date overrides (e.g., for specific students or groups).

---

### Groups

#### List Group Categories in a Course
```
GET /api/v1/courses/:course_id/group_categories
```
Returns all group categories (sets of groups) within a course.

---

#### List Groups in a Category
```
GET /api/v1/group_categories/:group_category_id/groups
```
Returns all groups within a specific group category.

---

#### List Groups in a Course
```
GET /api/v1/courses/:course_id/groups
```
Returns all groups in a course.

---

#### List Current User's Groups
```
GET /api/v1/users/self/groups
```
Returns all groups the authenticated user belongs to.

---

#### List Users in a Group
```
GET /api/v1/groups/:group_id/users
```
Returns all users (members) in a specific group.

**Key response fields:**
| Field | Type | Description |
|-------|------|-------------|
| `id` | int | Canvas user ID |
| `name` | string | User display name |

---

## Pagination

Canvas paginates large result sets using HTTP `Link` headers. BridgeIDE handles this automatically in [`doorman/canvas_client.py`](../doorman/canvas_client.py):

- `_next_link(response)` — parses the `Link` header to extract the `rel="next"` URL
- `_paginate(url, params)` — async generator that yields all pages until no next link is found

All list endpoints automatically return complete results across all pages.

---

## Usage Patterns

### 1. Authentication Callback (`auth_canvas_callback`)

Defined in [`doorman/main.py`](../doorman/main.py):

1. Receive authorization code from Canvas redirect
2. `POST /login/oauth2/token` — exchange code for tokens
3. `GET /api/v1/users/self` — fetch Canvas user profile
4. Create or update user in BridgeIDE database with encrypted refresh token
5. Issue a BridgeIDE JWT for the session

### 2. Course Detail Fetching (`api_course_detail`)

Defined in [`doorman/main.py`](../doorman/main.py):

1. `GET /api/v1/courses` — list user's courses
2. `GET /api/v1/courses/:course_id/enrollments` (with `group_ids` + `avatar_url`) — get all enrollments and group memberships
3. `GET /api/v1/courses/:course_id/assignments` — list assignments
4. `GET /api/v1/courses/:course_id/group_categories` — list group categories
5. `GET /api/v1/group_categories/:group_category_id/groups` — list groups per category
6. `GET /api/v1/groups/:group_id/users` — list members per group
7. Determine user role (Teacher/TA/Student) from enrollment type
8. Return structured course data to the frontend

### 3. Due Date Monitoring (Cerberus)

Defined in [`cerberus/services/due_date_monitor.py`](../cerberus/services/due_date_monitor.py):

- Runs as a background polling service at a configurable interval (`DUE_DATE_POLL_INTERVAL_SECONDS`)
- Uses the first instructor's Canvas refresh token from the database
- `GET /api/v1/courses/:course_id/assignments/:assignment_id` — fetches assignment due date
- Compares `due_at` against current UTC time
- Enforces read-only mode on projects past their due date
- Disabled if `CANVAS_BASE_URL` is not configured

---

## Notes

- **Read-only:** All Canvas API usage is GET-only. BridgeIDE never writes to Canvas.
- **Rate limiting:** No explicit rate limit handling is implemented; Canvas API defaults apply. HTTP 429 errors surface via `raise_for_status()`.
- **No response models:** Canvas responses are handled as generic `dict` objects — no TypedDict or Pydantic models wrap Canvas response shapes.
- **Token refresh:** Reactive — triggered when a request fails due to an expired token, not proactively.
- **Dev bypass:** A development mode flag allows skipping Canvas auth entirely. It is disabled by default in production.
