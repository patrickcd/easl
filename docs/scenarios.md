# Case Notes System



## Staff - System Interactions


| Role | Location | High-Level Activity | System Interactions |
| :--- | :--- | :--- | :--- |
| **Outreach Staff** | Street | Initial Engagement | `Lookup Client` - `Create Client` - `Create Encounter` - `Log Note` |
| **Outreach Staff** | Street | Rapid Observation | `Lookup Client` - `Create Encounter` - `Log Note` |
| **Multi-Disciplinary Team** | Meeting Space | Case Reconciliation | `Lookup Client` - `View Timeline` - `Merge Records` |
| **Specialist Clinician** | Field Office | Structured Clinical Review | `Lookup Client` - `Create Encounter` - `Log Note` - `Attach Document` |
| **Management** | Main Office | Project Oversight | `Lookup Project` - `View Metrics` - `Generate Report` |
| **Compliance / Admin** | Main Office | Information Governance | `Lookup Client` - `View Timeline` - `Export Data` |
| **Outreach Staff** | Any | Identity Evolution | `Lookup Client` - `Update Client` |


---

# Appendix: Functional Specifications


## System Functionality

 ### 1. Lookup Operations (Discovery)

 These functions are the entry point for almost every workflow. They must be fast, highly searchable, and context-aware.

 #### Lookup Client

 - Contextual View: 20 Most Recently Updated Clients in Current Project
 - Search by Name: Fuzzy search on First Name and Last Name.
 - Search by Alias: Search using unconfirmed nicknames or street names.
 - Search by Identifier: Search via Date of Birth or other physical descriptors.
 - Personalized View: "My Recent Encounters / Clients."
 - Result Preview: Display key identifiers (Alias, Initials, Physical Traits) in the search results list to prevent selecting the wrong person.

 #### Lookup Project

 - Search by Name: Filter projects by title or commissioner name.
 - Status Filter: Toggle between "Active" / "Inactive" projects.

 ────────────────────────────────────────────────────────────────────────────────

 ### 2. Creation & Capture Operations (Data Entry)

 These operations focus on minimizing "typing fatigue" for staff working in the field.

 #### Create Client

 - Quick Create: A minimal form for immediate entry (e.g., Nickname + Gender/Age estimate).
 - Full Profile Creation: A comprehensive form for legal identity (Legal Name, DOB, Address, etc.).

 #### Create Encounter

 - Auto-Population: Automatically capture the current Timestamp, Staff Member (User), and GPS Location (if permitted).
 - Metadata Setup: Define encounter duration and location type (Street, Office, Phone, etc.).

 #### Log Note

 - Template Selection: Choose from pre-defined categories (e.g., Mental Health Review, Housing Check-in).
 - Guided Input: Load specific section headings based on the selected template.
 - Rich Text Entry: Support formatted text for clinical narratives.
 - Risk Flagging: A mandatory selection for Risk Level (Low → Critical).
 - Follow-up Trigger: A toggle to set a "Requires Follow-up" flag and due date.

 #### Attach Document

 - File Upload: Link external files (PDFs, images) directly to an Encounter or Note.
 - Direct Capture: (Mobile only) Use device camera to snap a photo and attach it immediately to a note.


 ### 3. Management & Reconciliation Operations (Maintenance)

 These functions handle the "cleanup" and lifecycle management of data.

 #### Merge Records

 - Automated Reparenting: Move all child records (Encounters, Notes, Attachments) from the "Source" record to the "Target" record.
 - Duplicate Detection: Identify potential duplicate clients based on similar aliases or attributes.
 - Conflict Review: Show side-by-side comparison of two records before merging.

 #### Update Client

 - Identity Transition: Update status from Alias to Confirmed.


 ### 4. Reporting & Compliance Operations (Output)

 #### View Metrics

 - Aggregated Counts: Display total encounters per project or per clinician.
 - Trend Analysis: Visualize risk levels or follow-up completion rates over time.

 #### Generate Report

 - Project Summary: Compile encounter counts and hours spent into a structured PDF/Excel document for commissioners.
 - Scheduled Reporting: Automated generation of weekly activity summaries.

 #### Export Data (DSAR/Audit)

 - Client Data Bundle: Package all personal information, encounter history, and attached documents into a single, downloadable archive.
 - Audit Log Export: Extract the immutable change history for a specific record to prove compliance.



## BDD Scenarios

 #### 1. Initial Engagement (New Client)

 - Given a staff member meets a person not currently in the system
 - When they search for the individual, find no matches, create a new client profile, start a new encounter, and log an initial note
 - Then a new Client record is created, and a corresponding Encounter and Note are successfully linked.

 #### 2. Rapid Observation (Existing Client)

 - Given a staff member is interacting with a known client
 - When they look up the existing client, initiate a new encounter, and quickly log a brief observation
 - Then the existing Client record is updated with a new Encounter and a Note without creating duplicate profiles.

 #### 3. Case Reconciliation (Duplicate Resolution)

 - Given a team identifies two separate profiles belonging to the same individual
 - When they look up both profiles, review their respective timelines, and trigger a merge command
 - Then one profile is retired, and all associated Encounters and Notes from both profiles are automatically reparented to the surviving record.

 #### 4. Structured Clinical Review (Professional Assessment)

 - Given a clinician is performing a scheduled assessment
 - When they look up the client, start a new encounter, select a guided template, input structured clinical data, and attach supporting documents
 - Then a high-fidelity, formatted clinical note is saved with all attachments correctly linked to that specific encounter.

 #### 5. Project Oversight (Management Reporting)

 - Given a manager needs to review project performance
 - When they look up a specific project and view its aggregated metrics and activity counts
 - Then the system generates or displays a summarized report of all activities associated with that project.

 #### 6. Information Governance (Compliance/DSAR)

 - Given an administrator must respond to a Subject Access Request
 - When they look up a client, review their entire interaction timeline, and trigger a data export
 - Then a complete package containing all notes, encounters, and attachments for that client is generated for export.

 #### 7. Identity Evolution (Trust Transition)

 - Given a client has been operating under an alias
 - When a worker looks up the alias profile and updates it with legal names, date of birth, and status change to "Confirmed"
 - Then the identity is updated while ensuring all historical notes remain perfectly linked to the newly confirmed identity.