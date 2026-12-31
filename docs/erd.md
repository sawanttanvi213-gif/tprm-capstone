# TPRM Flexible Database Entity Relationship Diagram

This ERD represents the proposed flexible database structure for the TPRM proof of concept. Questionnaire sections, questions, and answer options are stored as records, allowing questionnaire designs to change without requiring changes to the underlying database schema.

```mermaid
erDiagram

    USER {
        int user_id PK
        string name
        string email
        string role
        string status
    }

    THIRD_PARTY {
        int third_party_id PK
        string name
        string category
        string contact_information
        string status
    }

    QUESTIONNAIRE_TEMPLATE {
        int template_id PK
        string template_name
        string description
        int version
        string status
        int created_by FK
        date created_date
    }

    SECTION {
        int section_id PK
        int template_id FK
        string section_name
        string description
        int display_order
    }

    QUESTION {
        int question_id PK
        int section_id FK
        string question_text
        string question_type
        int display_order
        boolean required
        float weight
        string active_status
    }

    QUESTION_OPTION {
        int option_id PK
        int question_id FK
        string option_text
        string option_value
        float score_value
        int display_order
    }

    QUESTIONNAIRE_INSTANCE {
        int instance_id PK
        int template_id FK
        int third_party_id FK
        int assigned_to FK
        date assigned_date
        date due_date
        date submission_date
        string status
    }

    RESPONSE {
        int response_id PK
        int instance_id FK
        int question_id FK
        string response_value
        int selected_option_id FK
        int submitted_by FK
        date last_updated
    }

    REVIEW {
        int review_id PK
        int instance_id FK
        int reviewer_id FK
        string review_status
        date review_date
    }

    COMMENT {
        int comment_id PK
        int review_id FK
        int question_id FK
        string comment_text
        int created_by FK
        date created_date
    }

    ASSESSMENT {
        int assessment_id PK
        int instance_id FK
        int reviewer_id FK
        date assessment_date
        string assessment_status
        string overall_notes
    }

    RISK_SCORE {
        int risk_score_id PK
        int assessment_id FK
        float score
        string risk_tier
        string rationale
    }

    MITIGATION_ACTION {
        int mitigation_id PK
        int assessment_id FK
        string action_description
        string owner
        date due_date
        string status
        date completion_date
    }

    REASSESSMENT {
        int reassessment_id PK
        int third_party_id FK
        int previous_assessment_id FK
        date scheduled_date
        date completed_date
        string status
    }

    USER ||--o{ QUESTIONNAIRE_TEMPLATE : creates

    QUESTIONNAIRE_TEMPLATE ||--o{ SECTION : contains
    SECTION ||--o{ QUESTION : contains
    QUESTION ||--o{ QUESTION_OPTION : provides

    QUESTIONNAIRE_TEMPLATE ||--o{ QUESTIONNAIRE_INSTANCE : creates
    THIRD_PARTY ||--o{ QUESTIONNAIRE_INSTANCE : receives
    USER ||--o{ QUESTIONNAIRE_INSTANCE : assigned_to

    QUESTIONNAIRE_INSTANCE ||--o{ RESPONSE : contains
    QUESTION ||--o{ RESPONSE : answered_by
    QUESTION_OPTION ||--o{ RESPONSE : selected_in
    USER ||--o{ RESPONSE : submits

    QUESTIONNAIRE_INSTANCE ||--o{ REVIEW : reviewed_in
    USER ||--o{ REVIEW : performs

    REVIEW ||--o{ COMMENT : contains
    QUESTION ||--o{ COMMENT : references
    USER ||--o{ COMMENT : creates

    QUESTIONNAIRE_INSTANCE ||--o| ASSESSMENT : results_in
    USER ||--o{ ASSESSMENT : performs

    ASSESSMENT ||--o| RISK_SCORE : generates
    ASSESSMENT ||--o{ MITIGATION_ACTION : requires

    THIRD_PARTY ||--o{ REASSESSMENT : scheduled_for
    ASSESSMENT ||--o{ REASSESSMENT : leads_to
