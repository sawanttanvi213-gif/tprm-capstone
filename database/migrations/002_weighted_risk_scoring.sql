-- Migration: weighted risk scoring set in the questionnaire builder.
-- Run once on an existing tprm_db (fresh installs get this from schema.sql).
--   USE tprm_db;
--   then open and run this file in MySQL Workbench.
--
-- Adds:
--   QuestionnaireTemplate.medium_threshold / high_threshold
--       Lowest score for the Medium and High tiers (Low always starts at 0).
--   Section.weight
--       The section's share of the total score, in %. Sections add up to 100.
--   QuestionScore
--       The reviewer's 0-100 risk score for a weighted text question.
--
-- Question.weight (% of its section) and QuestionOption.score_value
-- (0-100 risk for that answer) already exist and are now used.
--
-- Templates created before this migration have no weights, so they can't be
-- assigned or scored until a new version is created and weighted in the builder.

USE tprm_db;

ALTER TABLE QuestionnaireTemplate
  ADD COLUMN medium_threshold decimal(5,2) DEFAULT NULL,
  ADD COLUMN high_threshold decimal(5,2) DEFAULT NULL;

ALTER TABLE Section
  ADD COLUMN weight decimal(5,2) DEFAULT NULL AFTER display_order;

CREATE TABLE QuestionScore (
  question_score_id int NOT NULL AUTO_INCREMENT,
  instance_id int NOT NULL,
  question_id int NOT NULL,
  score decimal(5,2) NOT NULL,
  scored_by int DEFAULT NULL,
  scored_date datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (question_score_id),
  UNIQUE KEY instance_question (instance_id, question_id),
  KEY question_id (question_id),
  KEY scored_by (scored_by),
  CONSTRAINT questionscore_ibfk_1 FOREIGN KEY (instance_id) REFERENCES QuestionnaireInstance (instance_id) ON DELETE CASCADE,
  CONSTRAINT questionscore_ibfk_2 FOREIGN KEY (question_id) REFERENCES Question (question_id),
  CONSTRAINT questionscore_ibfk_3 FOREIGN KEY (scored_by) REFERENCES User (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
