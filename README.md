# BridgeIDE

A containerized cloud IDE platform with user authentication, project management, and real-time code execution.

## Overview

BridgeIDE is a microservices-based platform that provides isolated development environments through Docker containers. Users can authenticate, create projects, and interact with containerized workspaces via WebSocket connections.

### Architecture

```
                         ┌─────────────────────────────────────────────────────┐
                         │                    Frontend                          │
                         │              (Next.js, Port 3000)                    │
                         └─────────────────────────────────────────────────────┘
                                                 │
         ┌───────────────────────────────────────┼───────────────────────────────────────┐
         │                                       │                                       │
         ▼                                       ▼                                       ▼
┌─────────────────┐                   ┌─────────────────┐                   ┌─────────────────┐
│     Doorman     │                   │     Foundry     │                   │    Racketeer    │
│  (Auth Service) │◀─────────────────▶│ (Project Mgmt)  │◀─────────────────▶│(Container Mgmt) │
│   Port 3334     │                   │   Port 3335     │                   │   Port 3333     │
└────────┬────────┘                   └────────┬────────┘                   └────────┬────────┘
         │                                     │                                     │
         ▼                                     ▼                                     ▼
┌─────────────────┐                   ┌─────────────────┐                   ┌─────────────────┐
│    Users DB     │                   │   Projects DB   │                   │  Docker Engine  │
│  (PostgreSQL)   │                   │  (PostgreSQL)   │                   │                 │
│   Port 5432     │                   │   Port 5433     │                   │ [Example]       │
└─────────────────┘                   └─────────────────┘                   │ [TheRoost]      │
                                                                            └─────────────────┘
```

### Services

| Service         | Port | Description                                |
| --------------- | ---- | ------------------------------------------ |
| **Frontend**    | 3000 | Next.js web application                    |
| **Doorman**     | 3334 | User authentication and authorization      |
| **Foundry**     | 3335 | Project creation and management            |
| **Racketeer**   | 3333 | Container management and WebSocket routing |
| **Users DB**    | 5432 | PostgreSQL database for user data          |
| **Projects DB** | 5433 | PostgreSQL database for project metadata   |

## Features

- **User Authentication**: Secure login/registration via Doorman service with JWT tokens
- **Project Management**: Create, manage, and organize projects via Foundry service
- **On-Demand Container Startup**: Containers start automatically when users connect
- **Multi-User Support**: Multiple users can connect to the same project container
- **Real-time File Operations**: Create, read, update, delete, rename, move, and duplicate files
- **Interactive Terminals**: PTY sessions with auto-respawn, running inside containers
- **Project Isolation**: Each project runs in its own Docker container with mounted volumes
- **Modern Frontend**: Next.js-based web interface for the IDE

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Ports available: 3000, 3333, 3334, 3335, 5432, 5433

### 1. Start Services

```bash
# Build and start all containers
docker compose up --build -d

# Build with auth bypass (for development only)
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d

# Check status
docker compose ps
```

Expected output:

```
NAME                    STATUS
bridgeide-users-db      Up (healthy)
bridgeide-projects-db   Up (healthy)
bridgeide-doorman       Up (healthy)
bridgeide-foundry       Up (healthy)
bridgeide-racketeer     Up (healthy)
bridgeide-frontend      Up
example-project         Up
theroost-project        Up
```

### 2. Verify Health

```bash
# Check all service health endpoints
curl http://localhost:3333/health  # Racketeer
curl http://localhost:3334/health  # Doorman
curl http://localhost:3335/health  # Foundry

# View logs for all services
docker compose logs -f

# View logs for a specific service
docker compose logs -f racketeer
docker compose logs -f doorman
docker compose logs -f foundry
```

### 3. Access the Application

Open http://localhost:3000 in your browser to access the BridgeIDE frontend.

### 4. Connect via WebSocket (Programmatic Access)

```javascript
const io = require("socket.io-client");

// Connect to Example project
const socket = io("http://localhost:3333", {
    query: { project: "Example" }, // or 'TheRoost'
});

socket.on("connect", () => {
    console.log("✅ Connected to Racketeer!");

    // Read a file
    socket.emit("getFileContents", "file1.yml", (result) => {
        if (result.success) {
            console.log("File contents:", result.data);
        }
    });

    // Get project structure
    socket.emit("getProjectStructure", (result) => {
        if (result.success) {
            console.log("Project files:", result.data);
        }
    });

    // Create a terminal
    socket.emit("connectTerminal", "my-terminal", 30, 80, (result) => {
        console.log("Terminal created:", result);
    });
});

socket.on("terminalOutput", (data) => {
    process.stdout.write(data.data);
});
```

## Technology Stack

### Backend Services

- **Python 3.11**: Core language for Doorman, Foundry, and Racketeer
- **FastAPI/aiohttp**: Async web frameworks
- **python-socketio**: Socket.IO server for real-time communication
- **SQLAlchemy**: ORM for database operations
- **docker**: Official Docker SDK for Python
- **pydantic**: Configuration and validation
- **PostgreSQL 16**: Database for users and projects

### Frontend

- **Next.js**: React framework for the web application
- **TypeScript**: Type-safe JavaScript

## Project Structure

```
BridgeIDE/
├── doorman/                     # Authentication service
│   ├── Dockerfile
│   └── db/init.sql             # Database schema
├── foundry/                     # Project management service
│   ├── Dockerfile
│   └── db/init.sql             # Database schema
├── racketeer/                   # Container management service
│   ├── Dockerfile
│   ├── adapters/               # Socket.IO handlers
│   ├── services/               # Business logic
│   ├── models/                 # Data structures
│   └── config/                 # Configuration
├── frontend/                    # Next.js web application
│   ├── Dockerfile
│   └── src/                    # Source code
├── projects/                    # User project containers
│   ├── Example/
│   │   └── Dockerfile
│   └── TheRoost/
│       └── Dockerfile
├── docker-compose.yml           # Multi-container orchestration
└── README.md
```

## Configuration

### Environment Variables

Configure services via environment variables or a `.env` file:

```ini
# Database credentials
USERS_DB_USER=doorman
USERS_DB_PASSWORD=doorman_secret
USERS_DB_NAME=users

PROJECTS_DB_USER=foundry
PROJECTS_DB_PASSWORD=foundry_secret
PROJECTS_DB_NAME=projects

# Doorman (Auth)
DOORMAN_SECRET_KEY=change_me_in_production
DOORMAN_JWT_EXPIRY_HOURS=24

# General
NODE_ENV=development
```

**Doorman Configuration**: Change '.env.example' to '.env'

**Generating Doorman secrets** (required for production):

```bash
pip install cryptography  # if needed
python3 -c "import secrets; from cryptography.fernet import Fernet; print('DOORMAN_SECRET_KEY=' + secrets.token_hex(32)); print('DOORMAN_TOKEN_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

## Socket.IO API

### Connection

Connect with the `project` query parameter:

```javascript
const socket = io("http://localhost:3333", {
    query: { project: "Example" },
});
```

### File Operations

#### `getFileContents`

Read file contents.

```javascript
socket.emit("getFileContents", "path/to/file.txt", (result) => {
    if (result.success) {
        console.log(result.data);
    } else {
        console.error(result.error);
    }
});
```

**Returns**: `{success: boolean, data?: string, error?: string}`

#### `updateFile`

Write file contents.

```javascript
socket.emit("updateFile", "path/to/file.txt", "New content here");
```

On error, server emits `fileError` event.

#### `getProjectStructure`

Get complete directory structure.

```javascript
socket.emit("getProjectStructure", (structure) => {
    console.log("Files:", structure);
    // Returns array of file paths relative to project root
});
```

**Returns**: `string[]` (array of file paths)

#### `addItem`

Create new file or directory.

```javascript
// Create directory
socket.emit(
    "addItem",
    {
        itemPath: "new-folder",
        isDirectory: true,
    },
    (newStructure) => {
        console.log("Updated structure:", newStructure);
    },
);

// Create file
socket.emit(
    "addItem",
    {
        itemPath: "new-file.txt",
        isDirectory: false,
    },
    (newStructure) => {
        console.log("File created");
    },
);
```

**Returns**: `string[]` (updated project structure)

#### `moveItem` / `renameItem`

Move or rename file/directory.

```javascript
socket.emit(
    "moveItem",
    {
        itemPath: "old-name.txt",
        newItemPath: "new-name.txt",
    },
    (newStructure) => {
        console.log("Item moved");
    },
);

// renameItem works the same way
socket.emit(
    "renameItem",
    {
        itemPath: "file.txt",
        newItemPath: "renamed.txt",
    },
    (newStructure) => {
        console.log("Item renamed");
    },
);
```

**Returns**: `string[]` (updated project structure)

#### `deleteItem`

Delete file or directory.

```javascript
socket.emit(
    "deleteItem",
    {
        itemPath: "file-to-delete.txt",
    },
    (newStructure) => {
        console.log("Item deleted");
    },
);
```

**Returns**: `string[]` (updated project structure)

#### `duplicateItem`

Duplicate file or directory with automatic naming.

```javascript
socket.emit(
    "duplicateItem",
    {
        itemPath: "file.txt",
    },
    (newStructure) => {
        console.log('Created "file copy.txt"');
    },
);
```

**Naming Convention**:

- `file.txt` → `file copy.txt`
- `file copy.txt` → `file copy 2.txt`
- `file copy 2.txt` → `file copy 3.txt`

**Returns**: `string[]` (updated project structure)

### Terminal Operations

#### `connectTerminal`

Create new terminal session.

```javascript
socket.emit("connectTerminal", "terminal-id", 30, 80, (result) => {
    if (result.success) {
        console.log("Terminal ID:", result.terminalId);
    }
});
```

**Parameters**:

- `terminalId` (string): Unique identifier
- `rows` (number, optional): Terminal height (default: 30)
- `cols` (number, optional): Terminal width (default: 80)

**Returns**: `{success: boolean, terminalId?: string, error?: string}`

#### `terminalInput`

Send input to terminal.

```javascript
socket.emit(
    "terminalInput",
    {
        id: "terminal-id",
        data: "ls -la\n", // Don't forget the newline!
    },
    (result) => {
        console.log("Success:", result.success);
    },
);
```

**Returns**: `{success: boolean}`

#### `terminalResize`

Resize terminal.

```javascript
socket.emit("terminalResize", {
    id: "terminal-id",
    rows: 40,
    cols: 120,
});
```

#### `disconnectTerminal`

Close terminal session.

```javascript
socket.emit("disconnectTerminal", "terminal-id");
```

#### Server Events

Listen for terminal output:

```javascript
socket.on("terminalOutput", (data) => {
    console.log(`[${data.id}]`, data.data);
});

socket.on("terminalExited", (terminalId) => {
    console.log("Terminal exited (auto-respawning):", terminalId);
});
```

### Error Events

```javascript
socket.on("folderError", (error) => {
    console.error("Project error:", error);
});

socket.on("fileError", (error) => {
    console.error("File operation error:", error);
});
```

## Development

### Local Development (without Docker)

For development, you can run Racketeer locally:

```bash
# Install dependencies
pip install -r requirements.txt

# Ensure Docker daemon is running
docker ps

# Start project containers
docker compose up -d example-project theroost-project

# Run Racketeer locally
python -m racketeer.main

# Racketeer will connect to Docker and manage the containers
```

### Building Containers

```bash
# Build all containers
docker compose build

# Build specific service
docker compose build doorman
docker compose build foundry
docker compose build racketeer
docker compose build frontend

# Build project containers
docker compose build example-project
docker compose build theroost-project

# Force rebuild without cache
docker compose build --no-cache
```

### Monitoring

```bash
# Watch all logs
docker compose logs -f

# Watch specific service logs
docker compose logs -f doorman
docker compose logs -f foundry
docker compose logs -f racketeer
docker compose logs -f frontend

# Watch database logs
docker compose logs -f users-db
docker compose logs -f projects-db

# Check resource usage
docker stats

# Check container processes
docker exec bridgeide-racketeer ps aux
```

## Multi-User Support

Multiple users can connect to the same project container:

```bash
# Terminal 1
node client1.js  # Connects to Example project

# Terminal 2
node client2.js  # Also connects to Example project
```

Both clients can:

- Share terminal sessions (same terminal IDs)
- Perform file operations independently
- See each other's file changes via `getProjectStructure`

## Troubleshooting

### Connection Issues

**"Connection refused"**

- Check Racketeer is running: `docker compose ps`
- Verify port 3333: `lsof -i :3333`
- Check logs: `docker compose logs racketeer`

**"Project not found"**

- Verify project name: must match `projects.json`
- Check query parameter: `?project=Example` (case-sensitive)

### Container Issues

**Container won't start**

- Check Docker daemon: `docker info`
- Verify socket permissions: `ls -la /var/run/docker.sock`
- Rebuild: `docker compose build --no-cache`

**Racketeer can't connect to Docker**

- Verify socket mount in `docker-compose.yml`
- Check Racketeer logs for "Docker client initialized successfully"

### File Operation Failures

- Verify container is running: `docker ps | grep example-project`
- Test docker exec: `docker exec example-project ls /workspace`
- Check container logs: `docker compose logs example-project`

### Terminal Doesn't Work

- Verify bash installed: `docker exec example-project which bash`
- Check terminal logs: `docker compose logs racketeer | grep terminal`
- Ensure PTY support in container

### Port Already in Use

```bash
# Find process using port 3333
lsof -i :3333

# Kill it
kill -9 <PID>

# Or change Racketeer port
export RACKETEER_PORT=3334
docker compose up -d
```

## Security Considerations

**Note**: BridgeIDE includes authentication via Doorman, but is designed for development/educational purposes.

For production deployment, consider:

1. **Secret Management**: Change default passwords and use proper secret management (don't commit `.env` files)
2. **CORS**: Restrict origins (currently allows all: `*`)
3. **Rate Limiting**: Prevent abuse
4. **Input Validation**: Sanitize file paths and commands
5. **Command Whitelisting**: Restrict terminal operations
6. **Resource Limits**: CPU/memory limits per container
7. **Monitoring**: Logging and metrics aggregation
8. **Network Isolation**: Use Docker networks properly
9. **HTTPS**: Enable TLS for all services in production

## Stopping Services

```bash
# Stop all services
docker compose down

# Stop and remove volumes
docker compose down -v

# Stop but keep for restart
docker compose stop

# Restart services
docker compose restart
```

### Full wipe (reset databases)

To reset **all** data (users, projects DBs) and get a clean schema from `init.sql`:

```bash
docker compose down -v
docker compose up -d
```

This deletes the Docker volumes, so on the next `up` the databases start empty and run the init scripts again.

## What's Different from Traditional Approaches

| Feature              | Traditional Monolith | BridgeIDE           |
| -------------------- | -------------------- | ------------------- |
| Architecture         | Single process       | Microservices       |
| User authentication  | ❌                   | ✅ (Doorman)        |
| Project management   | ❌                   | ✅ (Foundry)        |
| Container isolation  | ❌                   | ✅ (Racketeer)      |
| Multi-user support   | ❌                   | ✅                  |
| Terminal persistence | ❌                   | ✅ (project-scoped) |
| Service separation   | ❌                   | ✅                  |
| Scalability          | Limited              | Horizontal          |

## Future Enhancements

1. **Resource Management**: CPU/memory limits per container
2. **Persistent Terminals**: Terminal state persistence across restarts
3. **Collaborative Editing**: Real-time collaboration support
4. **Metrics & Monitoring**: Prometheus/Grafana integration
5. **WebRTC Support**: Direct peer-to-peer connections
6. **Project Templates**: Pre-configured development environments

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

ISC

## Support

For issues or questions:

1. Check logs: `docker compose logs -f`
2. Review this documentation
3. Test with curl/browser developer tools
4. Open an issue with logs and configuration

---

**BridgeIDE**: Your bridge to containerized development environments!
