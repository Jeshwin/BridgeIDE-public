-- Foundry Database Initialization
-- Projects and Environments
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
-- Projects table
CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    -- URL-friendly name
    description TEXT,
    owner_id UUID NOT NULL,
    -- References users table in users-db
    container_name VARCHAR(255) UNIQUE NOT NULL,
    working_dir VARCHAR(512) DEFAULT '/workspace',
    docker_image VARCHAR(255) NOT NULL,
    status VARCHAR(50) DEFAULT 'created',
    -- 'created', 'running', 'stopped', 'error'
    last_accessed_at TIMESTAMP WITH TIME ZONE,
    metadata JSONB DEFAULT '{}',
    is_public BOOLEAN DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
-- Project activity log
CREATE TABLE IF NOT EXISTS project_activity (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    -- References users table in users-db
    action VARCHAR(100) NOT NULL,
    -- 'created', 'opened', 'file_edited', 'terminal_used', etc.
    details JSONB DEFAULT '{}',
    ip_address INET,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
-- Project collaborators (denormalized for performance)
CREATE TABLE IF NOT EXISTS project_collaborators (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'viewer',
    added_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, user_id)
);
-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_projects_owner_id ON projects(owner_id);
CREATE INDEX IF NOT EXISTS idx_projects_slug ON projects(slug);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_projects_container_name ON projects(container_name);
CREATE INDEX IF NOT EXISTS idx_project_activity_project_id ON project_activity(project_id);
CREATE INDEX IF NOT EXISTS idx_project_activity_user_id ON project_activity(user_id);
CREATE INDEX IF NOT EXISTS idx_project_collaborators_project_id ON project_collaborators(project_id);
CREATE INDEX IF NOT EXISTS idx_project_collaborators_user_id ON project_collaborators(user_id);
-- Updated_at trigger
CREATE OR REPLACE FUNCTION update_updated_at_column() RETURNS TRIGGER AS $$ BEGIN NEW.updated_at = CURRENT_TIMESTAMP;
RETURN NEW;
END;
$$ language 'plpgsql';
DROP TRIGGER IF EXISTS update_projects_updated_at ON projects;
CREATE TRIGGER update_projects_updated_at BEFORE
UPDATE ON projects FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
-- Instructor-defined environments (reusable project configurations)
CREATE TABLE IF NOT EXISTS environments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    owner_id UUID NOT NULL,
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
CREATE INDEX IF NOT EXISTS idx_environments_owner_id ON environments(owner_id);
CREATE INDEX IF NOT EXISTS idx_environments_course_id ON environments(course_id);
CREATE INDEX IF NOT EXISTS idx_environments_build_status ON environments(build_status);
DROP TRIGGER IF EXISTS update_environments_updated_at ON environments;
CREATE TRIGGER update_environments_updated_at BEFORE
UPDATE ON environments FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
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
