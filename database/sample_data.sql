-- Sample data for demoing Questionnaire Assignment (Issue #21).
-- Optional: run AFTER database/schema.sql, in MySQL Workbench:
--   USE tprm_db;
--   then open and run this file.
-- Safe to run more than once for users (re-running resets their role and password).
--
-- Demo logins - every account below uses the password: Password123!
--   admin@example.com      Admin
--   manager@example.com    Risk Manager
--   jsmith@example.com     Risk Submitter
--   mlee@example.com       Risk Submitter
--   dcohen@example.com     Risk Reviewer
--   sam.patel@example.com  Risk Reviewer

USE tprm_db;

SET @demo_password = 'scrypt:32768:8:1$PMqhmlafZ7pWRhhQ$d27d2712510f3c87dd4f574aba20d920129d74e16a927e90ced65c85a04a73caaaf4b5f0f4dafb315d8408941e0eaff81f26052386fde50e70eb9cd3f15d9ced';

INSERT INTO User (name, email, role, password_hash) VALUES
  ('Dov Admin',     'admin@example.com',   'Admin',          @demo_password),
  ('Riley Manager', 'manager@example.com', 'Risk Manager',   @demo_password),
  ('Jordan Smith',  'jsmith@example.com',  'Risk Submitter', @demo_password),
  ('Maya Lee',      'mlee@example.com',    'Risk Submitter', @demo_password),
  ('Dana Cohen',    'dcohen@example.com',     'Risk Reviewer',  @demo_password),
  ('Sam Patel',     'sam.patel@example.com',  'Risk Reviewer',  @demo_password)
ON DUPLICATE KEY UPDATE role = VALUES(role), password_hash = VALUES(password_hash);

INSERT INTO ThirdParty (name, category, contact_information) VALUES
  ('ABC Manufacturing', 'External Manufacturer', 'jsmith.abc@example.com'),
  ('XYZ Logistics',     'Logistics Provider',    'mlee.xyz@example.com');

INSERT INTO QuestionnaireTemplate (template_name, description, status) VALUES
  ('External Manufacturer Assessment', 'Quality and compliance questions for manufacturers', 'Active'),
  ('Supplier Quality Assessment',      'General supplier quality questions',                 'Active');
