# EASL Case Management System - Django Implementation

This document provides an overview of the technical implementation of the EASL Case Management Portal, built using Django.

## Quick Start

### Prerequisites
* Python 3.x
* Virtual environment active (`source .venv/bin/activate`)

### Development Workflow

#### 1. Starting the Server
To start the development server:
```bash
python manage.py runserver
```
The application will be available at `http://localhost:8000`.

#### 2. Managing the Database
All schema changes must be applied through Django's migration system.

**To create new migrations after changing `models.py`:**
```bash
python manage.py makemigrations easlweb
```

**To apply pending migrations to the database:**
```bash
python manage.py migrate
```

#### 3. Administrative Access
Access the management interface at `http://localhost:8000/admin`.

**To create a new administrative user:**
```bash
python manage.py createsuperuser
```

---

## Design

### Architecture Overview
The application follows a **Person-Centric Relational Model**. Unlike the legacy system where data was fragmented and text-based, this design enforces strict referential integrity. The core philosophy is that while projects and contracts provide the funding context, the *Client* remains the central, persistent entity.

### The Identity Model (Custom User)
We utilize a custom Django `User` model to support differentiated access levels and professional metadata:
* **Internal Staff**: Full employees of EASL.
* **External Clinicians**: Contracted specialists.
* **Professional Metadata**: Each user carries their profession and allocated hours, which are crucial for reporting.
* **Soft Assignment**: Users are linked to Projects via a Many-to-Many relationship. This allows for dashboard personalization without restricting operational flexibility (e.g., staff can still log tasks against any project).

### Data Schema Hierarchy

#### 1. Organizational Layer (The Funding Context)
* **Contract**: The highest level of agreement (e.g., Council Contracts).
* **Project**: A specific initiative funded by a contract.
* **Target**: Specific KPIs or goals assigned to a Project.

#### 2. Person Layer (The Service User)
* **Client**: The individual receiving care. Clients exist independently of projects, allowing them to move between different service streams while maintaining a single, unified history.
* **Borough**: A lookup table used for geographic categorization across Clients and Projects.

#### 3. Activity Layer (The Transactional Record)
This layer bridges the people with the organizational context.

* **Task Record (The "Encounter")**: Represents the *event*. It records who did what, when, where, and for how long. It links a `Staff` member, a `Project`, and optionally one or more `Clients` and a `Target`. Supports project-level tasks with no client attached.
* **Case Note (The "Narrative")**: Represents the *clinical observation*. It provides the detailed qualitative data required for compliance. Every note is tied to an `Author`, can optionally link to a `Project`, and can reference one or more `Clients`. Optionally linked to a `Task Record` for audit purposes.

### Key Design Patterns
* **Relational Integrity**: Foreign Keys ensure that no task can exist without a project. Many-to-Many `clients` fields on both `TaskRecord` and `CaseNote` allow for flexible client linkage (zero, one, or many per record).
* **Admin UX via Inlines**: To provide caseworkers and managers with immediate context, the Django Admin uses `TabularInline` heavily. Viewing a Client profile immediately reveals their entire chronological history of Task Records and Case Notes on a single screen.
