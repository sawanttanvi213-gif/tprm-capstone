-- Migration: user logins and new role names.
-- Run once on an existing tprm_db (fresh installs get this from schema.sql).
--   USE tprm_db;
--   then open and run this file in MySQL Workbench.
-- Afterwards, run database/sample_data.sql for demo logins, or create
-- an Admin with:  flask --app run create-admin

USE tprm_db;

ALTER TABLE User
  ADD COLUMN password_hash varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL AFTER email;

-- Old role names -> roles in docs/user-roles.md
UPDATE User SET role = 'Risk Manager'   WHERE role = 'Internal Administrator';
UPDATE User SET role = 'Risk Submitter' WHERE role = 'Third-Party Respondent';
UPDATE User SET role = 'Risk Reviewer'  WHERE role = 'Reviewer';
