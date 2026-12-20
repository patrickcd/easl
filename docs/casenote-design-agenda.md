# Case Notes: who should a note belong to?

**Purpose:** This paper is an agenda for a design discussion. It asks concrete questions about how case notes should relate to clients, meetings, and the service-delivery records used for contract reporting. The application has not yet been launched, so these decisions can still be made freely.

---

## The core question

Currently, one Case Note can be linked to several Clients. That means the system cannot produce a clean Case Note history for a single Client: a client’s timeline will include notes that also discuss other people, and notes about a client may be missed if they are not explicitly linked. Is that acceptable and desirable?

---

## Questions for EASL

### What a Case Note is

1. Should each Case Note relate to **only one Client**, even when it comes from a meeting about several people?
2. Is a Case Note a record **about a client**, or a record **of a meeting / conversation**?
3. Can a Case Note exist without being linked to any client — for example, a general project reflection or team note?

### Client records are informal

4. Because Client records are intentionally not formal patient records and often use only an alias, does that reduce the need to keep each client’s notes strictly separated?
5. Even without strict patient-record rules, what are the practical risks if one client’s notes contain information about other clients?

### Multi-client meetings

6. When several clients are discussed in one meeting, is the content usually the **same** for every client, or does each client need their **own tailored note**?
7. Would staff accept creating one note per client from a single meeting, or would that feel like unnecessary duplicated work?
8. If several clients attend the same meeting, does the system need to remember that they were all in the room together?

### Task Records and contract reporting

9. If three clinicians attend one half-day meeting about five clients, should that meeting be reflected as **one Task Record** or **one Task Record per clinician**? Task Records are used to report service delivery against contract targets.
10. Should a Case Note be linked to the Task Record(s) that cover the work it describes? (This link is already optional in the current design.)

### Access and editing

11. If a staff member looks up a client, should they see only notes specifically about that client, or also shared notes where the client was one of several people mentioned?
12. If a note mentions several clients, who should be able to edit it?

---

## Why this matters now

- The application has no live data yet, so these choices are still cheap to change.
- The current model copies the old Word-document habit: one document, several clients. Keeping that is a deliberate choice, not a technical default.
- Even informal alias records need reliable lookup. If a client’s history is mixed up with notes about other people, it becomes harder for staff to see “what do we know about this person?”

---

## Current context

- **Case Note:** a piece of text written by a staff member. It may be linked to a project, to one or more clients, and optionally to a Task Record.
- **Client:** often alias-only; intentionally not a formal patient record.
- **Task Record:** used to track service delivery against contract targets; can involve several clients and is currently tied to one staff member.

---

## Options

| Option | What it means |
| :--- | :--- |
| **A. Shared notes** (current approach) | One note can belong to several clients, like the old Word documents. |
| **B. One note per client** | Every Case Note relates to exactly one client. A multi-client meeting produces several notes. |
| **C. Shared note with a primary client** | One note can still relate to several clients, but one is marked as the main subject. |
| **D. Hybrid** | Shared notes allowed for group minutes, but individual clinical notes are per-client. |

---

## Recommendation for discussion

**Option B: one Case Note per Client.**

This makes client histories clear, search reliable, and reporting straightforward. Multi-client meetings can still be captured by creating one note per client, possibly all linked to the same optional Task Record or meeting record so the shared context is not lost.

---

## Practical consequences to think about

- After a group meeting, staff would need to create more than one note. Could the app make this easy?
- If one meeting generates several notes, how does the system keep track that they all came from the same conversation?
- If a meeting also needs to be reported for contract targets, how should the number of Task Records relate to the number of clinicians present?

---

## Next step

Use this paper in a short workshop with clinicians, management, and anyone responsible for information governance. Capture answers to the questions above, then update the application design before launch.
