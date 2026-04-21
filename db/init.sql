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
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Assignment → environment mapping (one environment per assignment, reusable across many)
CREATE TABLE IF NOT EXISTS assignment_environments (
    course_id     INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    environment_id UUID NOT NULL REFERENCES environments(id) ON DELETE RESTRICT,
    created_at    TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (course_id, assignment_id)
);

-- Projects table (one per student/group per assignment, spawned from an environment)
-- For solo assignments: group_canvas_id is NULL, user_id identifies the owner
-- For group assignments: group_canvas_id is set; membership is verified via Canvas API
CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT, -- creator / solo owner
    group_canvas_id INTEGER,                                        -- NULL for solo assignments
    environment_id UUID NOT NULL REFERENCES environments(id) ON DELETE RESTRICT,
    course_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    container_name VARCHAR(255) UNIQUE NOT NULL,
    working_dir VARCHAR(512) DEFAULT '/workspace',
    docker_image VARCHAR(255) NOT NULL,
    status VARCHAR(50) DEFAULT 'created', -- 'created', 'running', 'stopped', 'error'
    last_accessed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Due date and read-only columns (safe for upgrades)
ALTER TABLE projects ADD COLUMN IF NOT EXISTS read_only BOOLEAN DEFAULT false;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS assignment_due_at TIMESTAMPTZ;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS course_id TEXT;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS assignment_id TEXT;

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

-- Environments
CREATE INDEX IF NOT EXISTS idx_environments_owner_id ON environments(owner_id);
CREATE INDEX IF NOT EXISTS idx_environments_build_status ON environments(build_status);

-- Assignment environments
CREATE INDEX IF NOT EXISTS idx_assignment_environments_env_id ON assignment_environments(environment_id);

-- Projects
CREATE INDEX IF NOT EXISTS idx_projects_user_id ON projects(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_group_canvas_id ON projects(group_canvas_id) WHERE group_canvas_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_projects_environment_id ON projects(environment_id);
CREATE INDEX IF NOT EXISTS idx_projects_course_id ON projects(course_id);
CREATE INDEX IF NOT EXISTS idx_projects_assignment_id ON projects(assignment_id);
CREATE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_projects_container_name ON projects(container_name);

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
    INSERT INTO environments (name, owner_id, language, language_version, packages, file_structure, scripts)
    VALUES
      ('Python Starter',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}'),

      ('Python + NumPy',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[{"name":"numpy","version":"latest"}]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}'),

      ('Node.js Starter',
       '00000000-0000-0000-0000-000000000001', 'nodejs', '20',
       '[]',
       '[{"name":"index.js","type":"file","locked":false}]',
       '{}'),

      ('C Starter',
       '00000000-0000-0000-0000-000000000001', 'c', 'C17',
       '[]',
       '[{"name":"main.c","type":"file","locked":false}]',
       '{}'),

      ('C++ Starter',
       '00000000-0000-0000-0000-000000000001', 'cpp', 'C++17',
       '[]',
       '[{"name":"main.cpp","type":"file","locked":false}]',
       '{}'),

      ('Java Starter',
       '00000000-0000-0000-0000-000000000001', 'java', '21',
       '[]',
       '[{"name":"Main.java","type":"file","locked":false}]',
       '{}'),

      ('R Starter',
       '00000000-0000-0000-0000-000000000001', 'r', '4.3',
       '[]',
       '[{"name":"main.R","type":"file","locked":false}]',
       '{}');
  END IF;
END $$;
