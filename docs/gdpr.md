It feels intuitive that handling patient/clinical data would require insurmountable regulatory hurdles, but in practice, the technical and legal requirements are very clearly defined and entirely manageable.

The biggest misconception in UK health and social care IT is that Microsoft gives you an automatic "pass" on GDPR. In reality, Microsoft only covers the physical cloud layer (ISO 27001). The law places all application-level responsibility (access controls, audit logging, redaction) squarely on the organisation.

 A purpose-built web app is actually far more compliant than Dataverse or SharePoint Word documents.

 Here is the exact checklist required to tick every UK data protection box for Special Category Patient Data (UK GDPR Article 9 & NHS Caldicott Guidelines):

 ────────────────────────────────────────────────────────────────────────────────

 ### 1. The 5 Compliance Boxes You Must Tick

 ```text
   ┌─────────────────────────────────────────────────────────────────────────────┐
   │                       UK HEALTHCARE DATA COMPLIANCE                         │
   │                                                                             │
   │  1. CLOUD RESIDENCY ──────► Hosted in AWS London / Azure UK South (ISO27001)│
   │  2. ENCRYPTION ───────────► TLS 1.3 in transit + AES-256 encrypted storage │
   │  3. AUTHENTICATION ───────► SSO via Entra ID (MFA required, zero passwords) │
   │  4. AUDIT LOGGING ────────► Immutable record of every patient note accessed │
   │  5. CERTIFICATIONS ───────► Cyber Essentials (£300) + NHS DSPT Assessment   │
   └─────────────────────────────────────────────────────────────────────────────┘
 ```

 #### Box 1: UK Data Residency & Cloud Security

 - Requirement: Special category clinical/patient data must reside in the UK.
 - How to tick it: Run the app on AWS London (eu-west-2) or Azure UK South. Both carry the exact same ISO 27001, SOC 2, and NHS-approved data center certifications that Dataverse uses.

 #### Box 2: Encryption at Rest and in Transit

 - Requirement: All patient notes must be encrypted on disk and over the wire.
 - How to tick it:
     - In transit: Standard HTTPS (TLS 1.3 via Let's Encrypt / Cloudflare).
     - At rest: The SQLite database file sits on an encrypted volume (LUKS / AWS EBS AES-256 encryption), and continuous Litestream backups to S3 are encrypted with SSE-S3.

 #### Box 3: Authentication & Least Privilege (Entra ID)

 - Requirement: No shared passwords, mandatory MFA, instant revocation when a caseworker leaves.
 - How to tick it: Delegate auth entirely to EASL's existing Microsoft Entra ID (Azure AD) via OAuth2/OIDC. You store zero passwords. Caseworkers log in with their work email + Authenticator app.

 #### Box 4: Clinical Audit Trail (Caldicott Principle 7)

 - Requirement: You must know who read or modified a patient's notes.
 - How to tick it: In Django/FastAPI, an audit middleware writes to an immutable audit_log table every time a caseworker views or updates a client record (timestamp, user_id, client_id, action).

 #### Box 5: The NHS DSPT & Cyber Essentials Badges

 - Cyber Essentials: A simple online security self-assessment (£300) managed by the UK National Cyber Security Centre (NCSC). Almost every NHS trust and council requires this badge.
 - NHS DSPT (Data Security and Protection Toolkit): An annual self-assessment for small healthcare/charity providers confirming standard procedures (staff training, incident reporting, DPAs).

 ────────────────────────────────────────────────────────────────────────────────

 ### 2. The Irony: The Current Solution is a Massive GDPR Violation

 Compare a clean web app to EASL's current setup:

 ┌───────────────────────────────┬─────────────────────────────────────────────────────────────────────────────────────────────┬─────────────────────────────────────────────────────────────────────┐
 │ Regulatory Area               │ EASL's Current Word Docs in SharePoint                                                      │ Purpose-Built Web App                                               │
 ├───────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────┤
 │ Access Control                │ All staff can see all notes for all clients in one giant Word file.                         │ Strict role-based access; staff only see what their project allows. │
 ├───────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────┤
 │ Audit Trails                  │ Zero log of who read what patient's mental health history.                                  │ Every view and edit is recorded in an immutable audit table.        │
 ├───────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────┤
 │ Subject Access Request (DSAR) │ Manual nightmare: copy-pasting from hundreds of pages across multiple Word docs.            │ Single click: export all notes for Client X into an encrypted PDF.  │
 ├───────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────┤
 │ Right to Erasure / Retention  │ Impossible to safely purge a single discharged patient's notes from a continuous Word file. │ Automated retention query: archive records 8 years after discharge. │
 └───────────────────────────────┴─────────────────────────────────────────────────────────────────────────────────────────────┴─────────────────────────────────────────────────────────────────────┘

 ────────────────────────────────────────────────────────────────────────────────

 ### 3. The Paperwork: What You Actually Hand to Commissioners

 When a council or NHS ICB asks for compliance proof, you supply three documents:
 1. Data Protection Impact Assessment (DPIA): A standard 5-page template describing how data is collected, encrypted, and restricted.
 2. Data Processing Agreement (DPA): Standard UK GDPR contract outlining controller-processor obligations.
 3. Cyber Essentials Certificate & NHS DSPT "Standards Met" Status.

 Once you have those three documents, you have ticked every box that any local authority or NHS procurement officer can legally ask for.


From a regulatory and legal standpoint (UK GDPR, Data Protection Act 2018, NHS Caldicott Principles, and local authority commissioning standards), Dataverse does not provide a single compliance advantage that a Django/SQLite
 application hosted on Azure UK South doesn't already meet.

 Because EASL is already a Microsoft customer, deploying a Python/Django app directly to Azure creates the exact same compliance umbrella.

 ────────────────────────────────────────────────────────────────────────────────

 ### The Side-by-Side Comparison on Azure

 ┌───────────────────────────────────┬─────────────────────────────────────┬──────────────────────────────────────────────────────┐
 │ Compliance & Security Requirement │ Dataverse / Power Apps              │ Django on Azure App Service (UK South)               │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ UK Sovereign Data Residency       │ Microsoft UK South Data Center      │ Microsoft UK South Data Center (Exact same building) │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ Microsoft Legal DPA / BAA         │ Covered under EASL's M365 Agreement │ Covered under EASL's Azure Customer Agreement        │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ Encryption at Rest & In Transit   │ TLS 1.3 + Azure AES-256 Storage     │ TLS 1.3 + Azure Managed Disk AES-256                 │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ User Identity & MFA               │ Microsoft Entra ID (Azure AD)       │ Microsoft Entra ID (via django-allauth / MSAL SSO)   │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ Clinical Audit Trails             │ Dataverse Audit Partitions          │ django-auditlog (Clean, queryable SQL table)         │
 ├───────────────────────────────────┼─────────────────────────────────────┼──────────────────────────────────────────────────────┤
 │ NHS DSPT & Cyber Essentials       │ Organization-level responsibility   │ Organization-level responsibility                    │
 └───────────────────────────────────┴─────────────────────────────────────┴──────────────────────────────────────────────────────┘

 ────────────────────────────────────────────────────────────────────────────────

 ### What You Gain by Running Django on Azure Instead of Dataverse

 1. Massive Cost Reduction:
     - Dataverse: Requires a Power Apps Per-User license for every single caseworker (£15 – £30 / user / month). For 20–30 staff, that is £4,000 – £10,000+ per year just in licensing.
     - Django on Azure: Runs on a single Azure App Service (B1 Basic) or Azure Container Apps in London for ~£10 – £25/month total for the entire charity, regardless of how many caseworkers log in.

 2. Single Sign-On (Zero Password Hassle):
    Caseworkers click "Sign in with Microsoft 365". Django validates their @easl.org.uk login against EASL’s Entra ID tenant with MFA. If a worker leaves EASL and IT disables their M365 account, they are instantly locked out
    of the Django app.

 3. Frontline UX & Speed:
    A Django + HTMX / Tailwind app serves pages in < 30 milliseconds and uses almost no battery or mobile data on a caseworker’s phone, compared to the heavy loading spinners and JavaScript bloat of Model-Driven Power Apps.

 4. Zero Vendor Lock-in & Full Code Ownership:
    Instead of being trapped in proprietary Microsoft solution XMLs that require specialised Dynamics consultants, the entire system is standard Python code that any developer (or modern AI coding assistant) can maintain and
    extend in minutes.