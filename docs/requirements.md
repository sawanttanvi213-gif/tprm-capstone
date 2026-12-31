# TPRM System Requirements

## 1. Project Purpose

The goal of this project is to develop a functional proof-of-concept Third-Party Risk Management (TPRM) system for one selected third-party category. The system should support the core third-party risk lifecycle while being flexible enough to support additional third-party categories, questionnaires, and risk criteria in future iterations.

## 2. Core Users

All users are internal to the client. Third parties do not log in; the client assesses each third party internally.

- Admin
- Risk Manager
- Risk Submitter
- Risk Reviewer

Permissions for each role are defined in [user-roles.md](user-roles.md).

## 3. Functional Requirements

### 3.1 Questionnaire Template Builder

- Allow internal users to create questionnaire templates.
- Allow questions to be added, edited, removed, and organized.
- Questionnaires should not be hard-coded.
- Support different questionnaire designs and templates.

### 3.2 Flexible Questionnaire Structure

- Changes to questionnaire questions should not require changes to the core database schema.
- The system should support multiple questionnaire templates.
- Templates should be reusable.

### 3.3 Questionnaire Instances

- Allow questionnaire instances to be created from templates.
- Each instance should be associated with a specific third party or assessment.
- Responses should be stored separately from the questionnaire template.

### 3.4 Questionnaire Response

- Allow Risk Submitters to view questionnaires assigned to them.
- Allow submitters to provide answers about the third party being assessed.
- Support saving and submitting questionnaire responses.

### 3.5 Review and Assessment

- Allow reviewers to view submitted questionnaire responses.
- Allow reviewers to provide comments and feedback.
- Support an evaluation process for submitted questionnaires.

### 3.6 Risk Scoring and Tiering

- Generate a risk score or tier based on assessment responses and defined criteria.
- Support additional assessment when elevated risks are identified.

### 3.7 Mitigation Tracking

- Track mitigation activities for identified risks.
- Support follow-up actions when additional risk treatment is required.

### 3.8 Workflow Tracking

The system should track questionnaires through their lifecycle, including:

1. Template Creation
2. Questionnaire Assignment
3. Questionnaire Completion
4. Submission
5. Review and Assessment
6. Risk Evaluation
7. Mitigation / Follow-Up
8. Completion or Reassessment

### 3.9 Monitoring and Reassessment

- Support ongoing monitoring of third parties.
- Support scheduled reassessments based on assigned risk tier.
- Track upcoming and overdue reassessments.

### 3.10 Notifications and Alerts

- Provide alerts or notifications for upcoming or overdue reassessments.

### 3.11 Dashboard

Provide a centralized dashboard showing relevant information such as:

- Third parties
- Questionnaire status
- Review progress
- Risk status / tier
- Mitigation activities
- Reassessment requirements

## 4. Data and Database Requirements

The database should be designed to:

- Support multiple questionnaire templates.
- Allow questions to change without modifying the overall database schema.
- Separate questionnaire templates from questionnaire instances.
- Store responses associated with individual questionnaire instances.
- Store reviewer comments and assessment results.
- Support risk scores or tiers.
- Support future expansion to additional third-party categories.

## 5. Scalability Requirement

The proof of concept will initially focus on one selected third-party category, but the design should allow additional third-party categories, questionnaires, and risk criteria to be incorporated in future iterations.

## 6. Open Requirements

The following items still require further confirmation or design decisions:

- Selected third-party category for the initial POC
- Final question types supported by the questionnaire builder
- Exact risk scoring and tiering rules
- Reassessment frequency by risk tier
- Notification mechanism
- Final review and approval workflow
