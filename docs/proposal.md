# Proposal & Architecture: Structured Case Notes & Outreach Management System

---

## 1. Executive Summary & Problem Statement

### The Current Situation
The outreach team (psychiatrists, nurses, and social workers) currently relies on two disconnected tools:
1. **A basic Task Tracking app** that records high-level encounters (time, client, duration, location).
2. **Large Word documents stored in SharePoint** (one per commissioned project) where staff append running clinical and social care case notes.

### The Problem
While Word documents offer initial typing flexibility, they create critical operational and compliance risks:
* **Zero Searchability & Reporting:** Finding a specific client's history or producing required metrics for local authority commissioners requires manual reading and copy-pasting.
* **Data Loss & Corruption Risks:** Multiple staff members editing the same large document leads to sync conflicts, overwrites, or accidental deletions.
* **Information Governance & GDPR Exposure:** Sensitive mental health, medical, and social notes are lumped together in one document. Staff cannot restrict access to specific sensitive entries, and responding to Subject Access Requests (DSAR) is cumbersome.
* **Disconnected Systems:** Case notes are not linked to the actual outreach encounters or tasks recorded in the app.

---

## 2. Proposed Solution & Staff Functionality

### The Solution: A Structured Case Management Portal
Replace the shared Word documents with a **centralised, secure Case Management Portal** built directly inside the organisation's existing Microsoft 365 / Power Platform environment.

This gives the team a structured database with simple, mobile-friendly forms, while maintaining the compliance and data protection standards already approved for their Microsoft tenant.

```mermaid
graph TD
    A[Client Record / Street Alias] --> B[Outreach Encounter / Task]
    B --> C[Case Note 1: Housing]
    B --> D[Case Note 2: Clinical / Psychiatric]
    B --> E[Case Note 3: Follow-up Action]
    
    style A fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    style B fill:#fff3e0,stroke:#f57c00,stroke-width:2px;
    style C fill:#e8f5e9,stroke:#388e3c,stroke-width:1px;
    style D fill:#e8f5e9,stroke:#388e3c,stroke-width:1px;
    style E fill:#e8f5e9,stroke:#388e3c,stroke-width:1px;
```

---

### Key Features for Outreach Staff & Management

#### A. Trust-Building & Street Identity Support
* **Street Aliases & Nicknames:** Outreach workers can register unconfirmed clients under informal street names (e.g., *"Blonde Brian by Brixton Station"*) alongside physical identifiers.
* **Progressive Identity Confirmation:** When trust is established and legal names/DOB are disclosed, the profile updates to "Confirmed" without losing any historical notes.
* **Duplicate Merging:** If two workers log notes under different nicknames for the same person, the records can be merged with a single click, reparenting all notes automatically.

#### B. Fast, Guided Note Taking
* **Pre-Populated Metadata:** Author, timestamp, and location link automatically—no typing required.
* **Note Categories & Templates:** Staff can select standardized note types (e.g. *Mental Health Review*, *Housing Check-in*, *Physical Health Observation*), which pre-load guided section headings.
* **Follow-up Reminders:** A simple toggle (*"Requires Follow-up"*) with a due date automatically adds the task to the worker's personalized dashboard.

#### C. Mobile & Tablet Ready
* Runs natively on smartphones and tablets for workers logging notes on the street or in hostels, as well as on desktop in the office.

#### D. Compliance, Security & Auditing
* **Automatic Audit Trail:** Every creation, edit, or status change is stamped with an immutable history (who changed what, and when).
* **Document & Email Attachments:** External medical summaries, referrals, or photos can be attached directly to the relevant case note or client record.
* **Legacy Archive Strategy:** Existing Word documents are locked as read-only historical archives in SharePoint. If needed, an archive document can be attached to a client's profile for continuity.

---

## 3. Technical Specification & Implementation Architecture

### Platform Stack
* **Runtime / Application:** Power Apps (Model-Driven App).
* **Database Layer:** Microsoft Dataverse (leveraging existing Power Apps Per-User licenses).
* **Identity & Access:** Microsoft Entra ID (native role-based access & MFA).
* **Workflow & Automation:** Power Automate (for high-risk alerts and review triggers).
* **Packaging / ALM:** Packaged as an independent Dataverse **Solution** (`OutreachCaseManagement`).

---

### Core Data Schema

```mermaid
erDiagram
    PROJECT ||--o{ CLIENT : funds
    CLIENT ||--o{ ENCOUNTER : receives
    ENCOUNTER ||--o{ CASE_NOTE : generates
    
    CLIENT {
        guid outreach_clientid PK
        string outreach_displayname "Primary Name (Calculated)"
        string outreach_alias "e.g. Blonde Brian"
        choice outreach_identitystatus "Confirmed / Alias / Anon"
        string outreach_firstname
        string outreach_lastname
        date outreach_dob
        string outreach_identifyingfeatures
    }

    ENCOUNTER {
        guid outreach_encounterid PK
        string outreach_name "Auto-Number (ENC-00104)"
        datetime outreach_datetime
        int outreach_duration_mins
        string outreach_location
        lookup outreach_staffid FK
        lookup outreach_clientid FK
        lookup outreach_projectid FK
    }

    CASE_NOTE {
        guid outreach_casenoteid PK
        string outreach_casenoteid_num "Auto-Number (CN-001420)"
        lookup outreach_encounterid FK
        lookup outreach_clientid FK
        choice outreach_notecategory "Clinical / Housing / General"
        richtext outreach_clinicalnarrative "Formatted Note Content"
        choice outreach_risklevel "Low / Medium / High / Critical"
        boolean outreach_requiresfollowup
        date outreach_followupdate
        lookup outreach_assignedto FK
    }

    PROJECT {
        guid outreach_projectid PK
        string outreach_name "e.g. Council Rough Sleeping"
        string outreach_commissioner
        date outreach_startdate
        date outreach_enddate
    }
```

---

### Key Technical Patterns

#### 1. Primary Name Power Fx Calculation (Client Display Name)
```powerfx
If(
    !IsBlank(outreach_lastname),
    If(!IsBlank(outreach_alias), 
       outreach_lastname & ", " & outreach_firstname & " (aka " & outreach_alias & ")",
       outreach_lastname & ", " & outreach_firstname
    ),
    "⭐ " & outreach_alias & " [Unconfirmed]"
)
```

#### 2. Project Column Opt-Ins (Sparse Column / Business Rules)
* A master `Case_Notes` table contains standard clinical and social observation fields.
* Dataverse **Business Rules** or **Form Projections** dynamically show or hide fields based on the parent `Project` (e.g. hiding psychiatric rating scales on housing-only projects), requiring no custom code or schema migrations.

#### 3. Security, Auditing & Governance
* **Auditing:** Enabled at table and column levels in Dataverse to meet local authority and NHS commissioning standards.
* **Retention:** Dataverse automated bulk-record retention jobs enforce data purging or anonymization policies based on retention schedules.

---

## 4. Implementation Next Steps

1. **Environment Setup:** Provision a dedicated **Development/Sandbox Environment** in the Power Platform Admin Center.
2. **Solution Container:** Create an unmanaged solution (`OutreachCaseManagement`).
3. **Data Schema Build:** Create the 4 core tables (`Projects`, `Clients`, `Encounters`, `Case Notes`) and their lookups.
4. **Model-Driven App Configuration:** Configure standard forms, subgrids (notes under client/encounter), and staff dashboards.
5. **Data Seeding & Verification:** Run synthetic data generation (using Python/Faker over the Dataverse OData API) to validate lookup performance and views.
6. **Export & Deploy:** Export the completed solution as **Managed** and import into the Production environment.


### Meeting notes

 - Uploads associate with a person / encounter
 - Shared documents. Meetings notes relating to multiple people.
 - Assessment documents are in a different bucket - they could be just a type of case note.
 - Searching - Project -> List 20 Last updated people -> or Search by name/alias/D.O.B/Chain Number
 - Shared Tables - staff + projects.