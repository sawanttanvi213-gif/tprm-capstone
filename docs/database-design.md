# Initial Database Design

## Purpose

This document outlines the initial database design for the Third-Party Risk Management (TPRM) proof of concept. The database is designed to support configurable questionnaire templates, questionnaire instances, responses, reviews, assessments, risk scoring, mitigation actions, and reassessments.

## Design Goal

The primary goal is to create a flexible database structure that allows questionnaire content to change without requiring changes to the underlying database schema.

Questions, sections, and answer options are stored as database records rather than fixed database columns. This allows authorized users to create and modify different questionnaire designs using the same database structure.

Questionnaire templates can be reused, while each questionnaire assigned to a third party is stored as a separate instance with its own responses, review information, assessment results, and status.

---

## Initial Entities

### 1. User

Stores information about users who interact with the system.

Possible attributes:

- user_id (Primary Key)
- name
- email
- role
- status

Roles (see [user-roles.md](user-roles.md)):

- Admin
- Risk Manager
- Risk Submitter
- Risk Reviewer

---

### 2. ThirdParty

Stores information about organizations or third parties being assessed.

Possible attributes:

- third_party_id (Primary Key)
- name
- category
- contact_information
- status

Examples of third-party categories may include suppliers, external manufacturers, customers, or other third-party partners.

---

### 3. QuestionnaireTemplate

Represents a reusable questionnaire design created through the form builder.

Possible attributes:

- template_id (Primary Key)
- template_name
- description
- version
- status
- created_by (Foreign Key → User)
- created_date

A template can be reused to create multiple questionnaire instances.

---

### 4. Section

Stores sections within a questionnaire template so that questions can be organized into logical groups.

Possible attributes:

- section_id (Primary Key)
- template_id (Foreign Key → QuestionnaireTemplate)
- section_name
- description
- display_order

Example sections may include Quality, Compliance, Operational Risk, or Manufacturing Capacity.

---

### 5. Question

Stores individual questions belonging to questionnaire sections.

Possible attributes:

- question_id (Primary Key)
- section_id (Foreign Key → Section)
- question_text
- question_type
- display_order
- required
- weight
- active_status

Possible question types may include:

- Yes / No
- Multiple Choice
- Dropdown
- Short Text
- Long Text
- Numeric / Score

Questions are stored as records so new questions can be added or existing questions modified without changing the database schema.

---

### 6. QuestionOption

Stores selectable answer options for questions such as multiple-choice, dropdown, or Yes/No questions.

Possible attributes:

- option_id (Primary Key)
- question_id (Foreign Key → Question)
- option_text
- option_value
- score_value
- display_order

For example, a question may have the following options:

- Yes
- No
- Not Applicable

The optional score_value can later be used as part of the risk evaluation or scoring process.

---

### 7. QuestionnaireInstance

Represents a questionnaire created from a reusable template for a specific third party.

Possible attributes:

- instance_id (Primary Key)
- template_id (Foreign Key → QuestionnaireTemplate)
- third_party_id (Foreign Key → ThirdParty)
- assigned_to (Foreign Key → User)
- assigned_date
- due_date
- submission_date
- status

Implemented statuses (defined in `app/workflow.py`; see [workflow.md](workflow.md)):

- Assigned
- In Progress
- Submitted
- Under Review
- Returned
- Approved
- Assessed
- Completed

The column's database default is `Draft`; the application treats `Draft` (and an empty status) as Assigned.

Each questionnaire instance maintains its own responses and workflow status while referencing the original questionnaire template.

---

### 8. Response

Stores answers submitted for individual questions within a questionnaire instance.

Possible attributes:

- response_id (Primary Key)
- instance_id (Foreign Key → QuestionnaireInstance)
- question_id (Foreign Key → Question)
- response_value
- selected_option_id (Foreign Key → QuestionOption, optional)
- submitted_by (Foreign Key → User)
- last_updated

The response_value field can store free-text or numeric responses, while selected_option_id can be used for questions with predefined answer options.

---

### 9. Review

Stores information about the review of a submitted questionnaire.

Possible attributes:

- review_id (Primary Key)
- instance_id (Foreign Key → QuestionnaireInstance)
- reviewer_id (Foreign Key → User)
- review_status
- review_date

A questionnaire instance may go through one or more reviews depending on the assessment workflow.

---

### 10. Comment

Stores reviewer comments, feedback, or clarification requests.

Possible attributes:

- comment_id (Primary Key)
- review_id (Foreign Key → Review)
- question_id (Foreign Key → Question, optional)
- comment_text
- created_by (Foreign Key → User)
- created_date

Comments may apply to a specific question or be used as general feedback for the assessment.

---

### 11. Assessment

Stores the formal assessment information generated after questionnaire responses have been reviewed.

Possible attributes:

- assessment_id (Primary Key)
- instance_id (Foreign Key → QuestionnaireInstance)
- reviewer_id (Foreign Key → User)
- assessment_date
- assessment_status
- overall_notes

The assessment represents the evaluation of the questionnaire and can be connected to risk scoring and mitigation activities.

---

### 12. RiskScore

Stores the risk score or risk tier associated with an assessment.

Possible attributes:

- risk_score_id (Primary Key)
- assessment_id (Foreign Key → Assessment)
- score
- risk_tier
- rationale

The exact scoring and tiering methodology will be finalized based on client requirements.

---

### 13. MitigationAction

Stores mitigation activities created when risks requiring additional action are identified.

Possible attributes:

- mitigation_id (Primary Key)
- assessment_id (Foreign Key → Assessment)
- action_description
- owner
- due_date
- status
- completion_date

Possible statuses may include:

- Open
- In Progress
- Completed

---

### 14. Reassessment

Tracks future reassessments of third parties.

Possible attributes:

- reassessment_id (Primary Key)
- third_party_id (Foreign Key → ThirdParty)
- previous_assessment_id (Foreign Key → Assessment)
- scheduled_date
- completed_date
- status

Reassessments allow the system to support ongoing monitoring after the initial third-party assessment.

---

## Initial Relationships

- One User can create multiple QuestionnaireTemplates.
- One QuestionnaireTemplate can contain many Sections.
- One Section can contain many Questions.
- One Question can contain multiple QuestionOptions where applicable.
- One QuestionnaireTemplate can generate many QuestionnaireInstances.
- One ThirdParty can have many QuestionnaireInstances.
- One QuestionnaireInstance can contain many Responses.
- Each Response is associated with one Question.
- A Response may reference a predefined QuestionOption.
- One QuestionnaireInstance can have one or more Reviews.
- One Review can contain multiple Comments.
- A Comment may be associated with a specific Question.
- A QuestionnaireInstance can result in an Assessment.
- An Assessment can generate a RiskScore.
- An Assessment can have multiple MitigationActions.
- One ThirdParty can have multiple Reassessments over time.
- A Reassessment may reference a previous Assessment.

---

## Flexible Questionnaire Approach

The questionnaire structure is separated into:

QuestionnaireTemplate → Section → Question → QuestionOption

This allows questionnaire content to be managed as data instead of being hard-coded into the database.

For example, if a questionnaire currently contains:

1. Does the third party meet required quality standards?
2. Does the third party have sufficient manufacturing capacity?
3. Does the third party meet regulatory requirements?

and the client later adds, removes, or modifies questions, only the records stored in the Question and QuestionOption tables need to change.

The underlying database schema remains unchanged.

This approach supports:

- Adding new questions
- Editing existing questions
- Removing or deactivating questions
- Organizing questions into sections
- Supporting different question types
- Creating multiple questionnaire templates
- Reusing questionnaire templates
- Creating questionnaire instances for individual third parties
- Supporting different questionnaire designs without redesigning the database
- Future expansion to additional third-party categories

---

## Questionnaire and Assessment Flow

The initial system flow is:

1. An authorized user creates a QuestionnaireTemplate.
2. Sections and Questions are added to the template.
3. QuestionOptions are added where required.
4. The template is used to create a QuestionnaireInstance for a ThirdParty.
5. The questionnaire is assigned to a Risk Submitter.
6. Responses are submitted and stored.
7. A reviewer reviews the submitted questionnaire and may add Comments.
8. An Assessment is completed.
9. A RiskScore or risk tier may be assigned.
10. MitigationActions may be created when required.
11. Future Reassessments may be scheduled.

---

## Workflow Status

The implemented questionnaire workflow is:

Assigned → In Progress → Submitted → Under Review → Approved → Assessed → Completed

with a correction loop Under Review → Returned → Submitted. The earlier proposal (Draft → Assigned → Submitted → Under Review → Finalized) was replaced. See [workflow.md](workflow.md) for who moves each step.

---

## Open Design Decisions

The following items require further confirmation or refinement:

- Final third-party category used for the initial POC
- Final supported question types
- Whether questionnaire template versioning is required
- Exact risk scoring and tiering methodology
- Relationship between individual questions and risk criteria
- Final review and approval workflow
- Mitigation tracking requirements
- Reassessment frequency and notification rules
- Whether multiple reviewers are required for an assessment
