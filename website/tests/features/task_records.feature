Feature: Task records
  EASL staff record service delivery as task records, against contract
  targets. Staff create and edit their own task records; other people's
  records are out of bounds; and every edit leaves a trace in the
  record's change history.

  Background:
    Given a project "Street Outreach Service"
      And EASL staff member "Alice"

  Scenario: Staff member creates a task record
    When Alice records a "Reflective Practice" task in the project, face-to-face, covering 1 session
    Then the task record appears in Alice's task records
      And the task record shows type "Reflective Practice" and 1 session

  Scenario: Staff member edits their own task record
    Given Alice recorded a "Reflective Practice" task with details "Initial plan"
    When Alice changes the task record details to "Revised plan"
    Then the task record shows details "Revised plan"

  Scenario: Staff member cannot edit another staff member's task record
    Given Alice recorded a "Reflective Practice" task with details "Initial plan"
      And EASL staff member "Bob"
    When Bob changes the task record details to "Tampered"
    Then the system refuses the edit as forbidden
      And the task record still shows details "Initial plan"

  Scenario: Edits to task records are audited
    Given Alice recorded a "Reflective Practice" task with details "Initial plan"
    When Alice changes the task record details to "Revised plan"
    Then the task record history shows an edit by Alice from "Initial plan" to "Revised plan"
