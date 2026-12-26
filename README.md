# JuniorTech

JuniorTech is a career-development platform designed for junior software
developers. It brings together early-career job opportunities, candidate
profile and application tracking, career-learning content, and
AI-assisted career tools.

> **Project status:** Sprint 1\
> **Repository:** \[Add repository URL\]\
> **Team:** \[Add team members\]

## Table of contents

-   [Project overview](#project-overview)
-   [Sprint 1 scope](#sprint-1-scope)
-   [Technology stack](#technology-stack)
-   [Architecture](#architecture)
-   [Prerequisites](#prerequisites)
-   [Getting started](#getting-started)
-   [Environment configuration](#environment-configuration)
-   [Running and testing](#running-and-testing)
-   [Project structure](#project-structure)
-   [Development workflow](#development-workflow)
-   [Documentation](#documentation)
-   [Current limitations and next
    steps](#current-limitations-and-next-steps)

## Project overview

JuniorTech aims to support junior developers throughout their job-search
and early-career journey.

The planned platform includes:

-   Junior-oriented job listings.
-   A developer profile and application-tracking area.
-   Content-management capabilities for job listings and career content.
-   Articles, research materials, and meetups.
-   AI-generated summaries of job descriptions.
-   AI-assisted interview practice for a selected job.
-   Company acceptance-rate information.

The features above describe the project direction. They should not be
interpreted as all being implemented in Sprint 1.

## Sprint 1 scope

Sprint 1 focuses on establishing the development foundation and
implementing the first authentication flows.

### Planned user stories

  -----------------------------------------------------------------------
  ID                      User story              Sprint 1 outcome
  ----------------------- ----------------------- -----------------------
  US 0.1                  Development             Establish a shared
                          infrastructure and      environment and verify
                          end-to-end setup        that the application
                                                  components can run
                                                  together.

  US 1.1.1                Junior registration     Allow a new junior user
                                                  to register with the
                                                  required details and
                                                  consent.

  US 1.1.2                Login and role-based    Authenticate registered
                          access (RBAC)           users and route them
                                                  according to their
                                                  role.
  -----------------------------------------------------------------------

### Main Sprint 1 capabilities

-   Registration for a junior account.
-   Validation of registration details and duplicate email handling.
-   Secure password hashing.
-   Login using registered credentials.
-   JWT-based authentication.
-   Role-based authorization for the supported user roles.
-   Initial routing:
    -   Junior: `S3`
    -   Content Manager: `S12`
-   Shared development setup and end-to-end integration.

The login screen is identified as `S1` and the registration screen as
`S2` in the project use-case documentation.

## Technology stack

The current project plan identifies the following technologies:

  Layer                                Technology
  ------------------------------------ ---------------------------
  Frontend                             React
  Backend                              Python
  Database / authentication services   Supabase
  Development environment              Docker and Docker Compose
  Version control                      Git and GitHub
  Work and sprint tracking             Azure DevOps

> Confirm the exact framework and library versions in the project
> manifests (for example, `package.json` and the Python dependency
> file). This README intentionally does not guess versions.

## Architecture

At a high level, the application is organized into these components:

1.  **React frontend** -- user interface for registration, login, and
    application screens.
2.  **Python backend** -- application API and server-side validation,
    authentication, and authorization logic.
3.  **Supabase** -- managed data and authentication-related services
    used by the project.
4.  **Docker Compose** -- local orchestration of the components
    configured for containerized development.

The backend must enforce authorization for protected operations. Hiding
a frontend screen alone is not sufficient to protect an API or resource.

## Prerequisites

Install the tools required by the repository configuration:

-   Git.
-   Docker Desktop with Docker Compose.
-   Node.js and npm, if running the frontend outside Docker.
-   Python, if running the backend outside Docker.
-   Access to the project's Supabase instance and its required
    credentials.

Use the versions specified by the repository's configuration files where
available.

## Getting started

### 1. Clone the repository

``` bash
git clone <REPOSITORY_URL>
cd <REPOSITORY_DIRECTORY>
```

Replace the placeholders with the actual GitHub repository URL and
directory name.

### 2. Configure environment variables

Create the environment file or files expected by the application. See
[Environment configuration](#environment-configuration).

Do not commit secrets, API keys, passwords, or private connection
strings.

### 3. Start the application with Docker Compose

From the directory containing the project's `compose.yaml` or
`docker-compose.yml` file, run:

``` bash
docker compose up --build
```

To stop the services:

``` bash
docker compose down
```

The actual service names, exposed ports, and health-check URLs are
defined by the Compose configuration. Check its output and configuration
before assuming a local URL.

### 4. Open the application

Use the frontend address and port configured in the Compose file or
frontend development configuration.

If the application does not start, check the container logs:

``` bash
docker compose logs
```

To follow logs for a specific service:

``` bash
docker compose logs -f <SERVICE_NAME>
```

## Environment configuration

The application requires configuration for its connected services. The
exact variable names must match the names read by the frontend, backend,
and Compose configuration.

Typical configuration categories include:

  -----------------------------------------------------------------------
  Configuration                       Purpose
  ----------------------------------- -----------------------------------
  Supabase project URL                Connect to the project's Supabase
                                      instance

  Supabase public/anon key            Frontend access where required by
                                      the application

  Supabase service-role key           Server-side privileged operations
                                      only; never expose to the browser

  Database connection settings        Used only if the backend connects
                                      directly to the database

  JWT signing secret or key           Used by the backend if it issues
                                      and verifies its own JWTs

  Frontend API base URL               Address of the backend API
  -----------------------------------------------------------------------

**Important:** This table describes configuration categories, not
confirmed variable names. Check the source code and example environment
files before creating the `.env` file.

Add environment files containing secrets to `.gitignore`. If the
repository does not yet contain an example file, add a `.env.example`
with variable names and safe placeholder values only.

## Running and testing

Run the checks configured by the repository.

### Frontend

The exact commands depend on the scripts in `frontend/package.json` (or
the actual frontend directory). Common scripts may include:

``` bash
npm install
npm run dev
npm test
```

Use only scripts that are actually defined in `package.json`.

### Backend

Install dependencies using the dependency manager and file configured by
the backend project. Run the backend's configured test command.

Do not assume a framework-specific command until the backend
configuration has been checked.

### End-to-end verification

For Sprint 1, verify at least these flows:

1.  A new junior can register with valid details.
2.  Invalid registration data is rejected with a useful validation
    response.
3.  An already-registered email cannot be registered again.
4.  Registration cannot proceed when required consent is missing.
5.  Passwords are not stored as plain text.
6.  A registered user can log in with valid credentials.
7.  Invalid login credentials are rejected.
8.  A successful login establishes the expected authenticated
    session/token.
9.  A junior cannot access content-manager-only resources.
10. Requests to protected endpoints without valid authentication are
    rejected.

Record test results and link the relevant tests and bugs to their Azure
DevOps work items.

## Project structure

The exact directory layout should reflect the repository. A suggested
high-level structure is:

``` text
JuniorTech/
├── frontend/                 # React application
├── backend/                  # Python API and server-side logic
├── docs/                     # Project and technical documentation
│   └── uml/
│       └── sprint1/          # Sprint 1 UML source and exported diagrams
├── compose.yaml              # Or docker-compose.yml
├── .gitignore
└── README.md
```

This is a suggested structure, not a claim about the repository's
current folders. Adjust it to match the actual project.

## Development workflow

1.  Pull the latest changes from `main`.
2.  Create a feature branch for the work item.
3.  Make the change and run the relevant checks.
4.  Commit with a message that references the Azure DevOps work item
    where applicable.
5.  Open a Pull Request.
6.  Request review from the designated team member.
7.  Merge only after the required review and checks pass.
8.  Update the Azure DevOps work item and its state.

Suggested branch naming:

``` text
feature/<short-description>
bugfix/<short-description>
```

## Documentation

Project documentation and sprint artifacts are maintained in Azure
DevOps Wiki and Boards.

Sprint 1 documentation should include:

-   Sprint Goal and Sprint Backlog.
-   Definition of Done.
-   `UML sprint planning` page with the Use Case and Activity diagrams.
-   Daily Scrum records.
-   Test plan and test results.
-   Sprint Review.
-   Sprint Retrospective (project page: `מסקנות הספרינט`).
-   Release 1 notes and run instructions.

## Current limitations and next steps

Sprint 1 is not intended to deliver the entire JuniorTech platform.
Features such as job discovery, application tracking, AI job summaries,
interview simulation, and content publishing remain part of the broader
product backlog unless explicitly completed and accepted in a later
sprint.

Update this README whenever setup instructions, dependencies,
environment variables, ports, tests, or implemented capabilities change.
