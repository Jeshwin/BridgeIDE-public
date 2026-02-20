-- BridgeIDE Unified Database Initialization
-- All tables for Doorman (auth) and Foundry (projects/environments) in one database

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Updated_at trigger function (used by projects and environments)
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- =============================================================================
-- DOORMAN TABLES
-- =============================================================================

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    username VARCHAR(100) UNIQUE NOT NULL,
    display_name VARCHAR(255),
    avatar_url VARCHAR(512),
    canvas_id BIGINT UNIQUE,
    canvas_refresh_token TEXT,
    is_teacher BOOLEAN DEFAULT false
);

-- Add is_teacher column to existing tables (safe for upgrades)
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_teacher BOOLEAN DEFAULT false;

-- Sessions table (for tracking active sessions)
CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(255) NOT NULL,
    ip_address INET,
    user_agent TEXT,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMP WITH TIME ZONE
);

-- Refresh tokens table
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(255) NOT NULL UNIQUE,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMP WITH TIME ZONE
);

-- =============================================================================
-- FOUNDRY TABLES
-- =============================================================================

-- Projects table
CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    container_name VARCHAR(255) UNIQUE NOT NULL,
    working_dir VARCHAR(512) DEFAULT '/workspace',
    docker_image VARCHAR(255) NOT NULL,
    status VARCHAR(50) DEFAULT 'created', -- 'created', 'running', 'stopped', 'error'
    last_accessed_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB DEFAULT '{}',
    is_public BOOLEAN DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Project permissions (links users to projects with roles)
CREATE TABLE IF NOT EXISTS project_permissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL DEFAULT 'viewer', -- 'owner', 'editor', 'viewer'
    granted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    granted_by UUID REFERENCES users(id),
    UNIQUE(user_id, project_id)
);

-- Project activity log
CREATE TABLE IF NOT EXISTS project_activity (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action VARCHAR(100) NOT NULL, -- 'created', 'opened', 'file_edited', 'terminal_used', etc.
    details JSONB DEFAULT '{}',
    ip_address INET,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Project collaborators
CREATE TABLE IF NOT EXISTS project_collaborators (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL DEFAULT 'viewer',
    added_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, user_id)
);

-- Instructor-defined environments (reusable project configurations)
CREATE TABLE IF NOT EXISTS environments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    language VARCHAR(100) NOT NULL,
    language_version VARCHAR(50) NOT NULL,
    packages JSONB DEFAULT '[]',
    file_structure JSONB DEFAULT '[]',
    scripts JSONB DEFAULT '{}',
    docker_image VARCHAR(255),
    build_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    course_id INTEGER,
    assignment_id INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- TRIGGERS
-- =============================================================================

DROP TRIGGER IF EXISTS update_projects_updated_at ON projects;
CREATE TRIGGER update_projects_updated_at
    BEFORE UPDATE ON projects
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_environments_updated_at ON environments;
CREATE TRIGGER update_environments_updated_at
    BEFORE UPDATE ON environments
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- INDEXES
-- =============================================================================

-- Users
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_canvas_id ON users(canvas_id) WHERE canvas_id IS NOT NULL;

-- Sessions
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);

-- Refresh tokens
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens(user_id);

-- Projects
CREATE INDEX IF NOT EXISTS idx_projects_owner_id ON projects(owner_id);
CREATE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_projects_container_name ON projects(container_name);

-- Project permissions
CREATE INDEX IF NOT EXISTS idx_project_permissions_user_id ON project_permissions(user_id);
CREATE INDEX IF NOT EXISTS idx_project_permissions_project_id ON project_permissions(project_id);

-- Project activity
CREATE INDEX IF NOT EXISTS idx_project_activity_project_id ON project_activity(project_id);
CREATE INDEX IF NOT EXISTS idx_project_activity_user_id ON project_activity(user_id);

-- Project collaborators
CREATE INDEX IF NOT EXISTS idx_project_collaborators_project_id ON project_collaborators(project_id);
CREATE INDEX IF NOT EXISTS idx_project_collaborators_user_id ON project_collaborators(user_id);

-- Environments
CREATE INDEX IF NOT EXISTS idx_environments_owner_id ON environments(owner_id);
CREATE INDEX IF NOT EXISTS idx_environments_course_id ON environments(course_id);
CREATE INDEX IF NOT EXISTS idx_environments_build_status ON environments(build_status);

-- =============================================================================
-- SEED DATA
-- =============================================================================

-- Dev placeholder instructor (must be inserted before environments seed)
INSERT INTO users (id, email, username, display_name, is_teacher)
VALUES (
    '00000000-0000-0000-0000-000000000001',
    'dev.instructor@bridgeide.local',
    'dev_instructor',
    'Dev Instructor',
    true
) ON CONFLICT (id) DO NOTHING;

-- Dev placeholder student
INSERT INTO users (id, email, username, display_name, is_teacher)
VALUES (
    '00000000-0000-0000-0000-000000000002',
    'dev.student@bridgeide.local',
    'dev_student',
    'Dev Student',
    false
) ON CONFLICT (id) DO NOTHING;

-- Seed default environments (only if table is empty)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM environments LIMIT 1) THEN
    INSERT INTO environments (name, owner_id, language, language_version, packages, file_structure, scripts, course_id, assignment_id)
    VALUES
      ('Python Starter',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}', 1, 1),

      ('Python + NumPy',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[{"name":"numpy","version":"latest"}]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}', 1, 1),

      ('Node.js Starter',
       '00000000-0000-0000-0000-000000000001', 'nodejs', '20',
       '[]',
       '[{"name":"index.js","type":"file","locked":false}]',
       '{}', 1, 1),

      ('C Starter',
       '00000000-0000-0000-0000-000000000001', 'c', 'C17',
       '[]',
       '[{"name":"main.c","type":"file","locked":false}]',
       '{}', 1, 1),

      ('C++ Starter',
       '00000000-0000-0000-0000-000000000001', 'cpp', 'C++17',
       '[]',
       '[{"name":"main.cpp","type":"file","locked":false}]',
       '{}', 1, 1),

      ('Java Starter',
       '00000000-0000-0000-0000-000000000001', 'java', '21',
       '[]',
       '[{"name":"Main.java","type":"file","locked":false}]',
       '{}', 1, 1),

      ('R Starter',
       '00000000-0000-0000-0000-000000000001', 'r', '4.3',
       '[]',
       '[{"name":"main.R","type":"file","locked":false}]',
       '{}', 1, 1);
  END IF;
END $$;
