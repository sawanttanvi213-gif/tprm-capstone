-- MySQL dump 10.13  Distrib 8.4.0, for macos13.2 (arm64)
--
-- Host: localhost    Database: tprm_db
-- ------------------------------------------------------
-- Server version	8.4.0

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `Assessment`
--

DROP TABLE IF EXISTS `Assessment`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Assessment` (
  `assessment_id` int NOT NULL AUTO_INCREMENT,
  `instance_id` int NOT NULL,
  `reviewer_id` int NOT NULL,
  `assessment_date` datetime DEFAULT CURRENT_TIMESTAMP,
  `assessment_status` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT 'In Progress',
  `overall_notes` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`assessment_id`),
  KEY `instance_id` (`instance_id`),
  KEY `reviewer_id` (`reviewer_id`),
  CONSTRAINT `assessment_ibfk_1` FOREIGN KEY (`instance_id`) REFERENCES `QuestionnaireInstance` (`instance_id`),
  CONSTRAINT `assessment_ibfk_2` FOREIGN KEY (`reviewer_id`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Comment`
--

DROP TABLE IF EXISTS `Comment`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Comment` (
  `comment_id` int NOT NULL AUTO_INCREMENT,
  `review_id` int NOT NULL,
  `question_id` int DEFAULT NULL,
  `comment_text` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `created_by` int NOT NULL,
  `created_date` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`comment_id`),
  KEY `review_id` (`review_id`),
  KEY `question_id` (`question_id`),
  KEY `created_by` (`created_by`),
  CONSTRAINT `comment_ibfk_1` FOREIGN KEY (`review_id`) REFERENCES `Review` (`review_id`) ON DELETE CASCADE,
  CONSTRAINT `comment_ibfk_2` FOREIGN KEY (`question_id`) REFERENCES `Question` (`question_id`),
  CONSTRAINT `comment_ibfk_3` FOREIGN KEY (`created_by`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `MitigationAction`
--

DROP TABLE IF EXISTS `MitigationAction`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `MitigationAction` (
  `mitigation_id` int NOT NULL AUTO_INCREMENT,
  `assessment_id` int NOT NULL,
  `action_description` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `owner` varchar(150) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `due_date` date DEFAULT NULL,
  `status` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT 'Open',
  `completion_date` date DEFAULT NULL,
  PRIMARY KEY (`mitigation_id`),
  KEY `assessment_id` (`assessment_id`),
  CONSTRAINT `mitigationaction_ibfk_1` FOREIGN KEY (`assessment_id`) REFERENCES `Assessment` (`assessment_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Question`
--

DROP TABLE IF EXISTS `Question`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Question` (
  `question_id` int NOT NULL AUTO_INCREMENT,
  `section_id` int NOT NULL,
  `question_text` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `question_type` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `display_order` int DEFAULT NULL,
  `required` tinyint(1) DEFAULT '0',
  `weight` decimal(10,2) DEFAULT NULL,
  `active_status` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'Active',
  PRIMARY KEY (`question_id`),
  KEY `section_id` (`section_id`),
  CONSTRAINT `question_ibfk_1` FOREIGN KEY (`section_id`) REFERENCES `Section` (`section_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `QuestionnaireInstance`
--

DROP TABLE IF EXISTS `QuestionnaireInstance`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `QuestionnaireInstance` (
  `instance_id` int NOT NULL AUTO_INCREMENT,
  `template_id` int NOT NULL,
  `third_party_id` int NOT NULL,
  `assigned_to` int DEFAULT NULL,
  `assigned_date` datetime DEFAULT CURRENT_TIMESTAMP,
  `due_date` date DEFAULT NULL,
  `submission_date` datetime DEFAULT NULL,
  `status` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT 'Draft',
  PRIMARY KEY (`instance_id`),
  KEY `template_id` (`template_id`),
  KEY `third_party_id` (`third_party_id`),
  KEY `assigned_to` (`assigned_to`),
  CONSTRAINT `questionnaireinstance_ibfk_1` FOREIGN KEY (`template_id`) REFERENCES `QuestionnaireTemplate` (`template_id`),
  CONSTRAINT `questionnaireinstance_ibfk_2` FOREIGN KEY (`third_party_id`) REFERENCES `ThirdParty` (`third_party_id`),
  CONSTRAINT `questionnaireinstance_ibfk_3` FOREIGN KEY (`assigned_to`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `QuestionnaireTemplate`
--

DROP TABLE IF EXISTS `QuestionnaireTemplate`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `QuestionnaireTemplate` (
  `template_id` int NOT NULL AUTO_INCREMENT,
  `template_name` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` text COLLATE utf8mb4_unicode_ci,
  `version` int DEFAULT '1',
  `status` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'Draft',
  `created_by` int DEFAULT NULL,
  `created_date` datetime DEFAULT CURRENT_TIMESTAMP,
  `medium_threshold` decimal(5,2) DEFAULT NULL,
  `high_threshold` decimal(5,2) DEFAULT NULL,
  PRIMARY KEY (`template_id`),
  KEY `created_by` (`created_by`),
  CONSTRAINT `questionnairetemplate_ibfk_1` FOREIGN KEY (`created_by`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `QuestionOption`
--

DROP TABLE IF EXISTS `QuestionOption`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `QuestionOption` (
  `option_id` int NOT NULL AUTO_INCREMENT,
  `question_id` int NOT NULL,
  `option_text` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `option_value` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `score_value` decimal(10,2) DEFAULT NULL,
  `display_order` int DEFAULT NULL,
  PRIMARY KEY (`option_id`),
  KEY `question_id` (`question_id`),
  CONSTRAINT `questionoption_ibfk_1` FOREIGN KEY (`question_id`) REFERENCES `Question` (`question_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `QuestionScore`
--

DROP TABLE IF EXISTS `QuestionScore`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `QuestionScore` (
  `question_score_id` int NOT NULL AUTO_INCREMENT,
  `instance_id` int NOT NULL,
  `question_id` int NOT NULL,
  `score` decimal(5,2) NOT NULL,
  `scored_by` int DEFAULT NULL,
  `scored_date` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`question_score_id`),
  UNIQUE KEY `instance_question` (`instance_id`,`question_id`),
  KEY `question_id` (`question_id`),
  KEY `scored_by` (`scored_by`),
  CONSTRAINT `questionscore_ibfk_1` FOREIGN KEY (`instance_id`) REFERENCES `QuestionnaireInstance` (`instance_id`) ON DELETE CASCADE,
  CONSTRAINT `questionscore_ibfk_2` FOREIGN KEY (`question_id`) REFERENCES `Question` (`question_id`),
  CONSTRAINT `questionscore_ibfk_3` FOREIGN KEY (`scored_by`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Reassessment`
--

DROP TABLE IF EXISTS `Reassessment`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Reassessment` (
  `reassessment_id` int NOT NULL AUTO_INCREMENT,
  `third_party_id` int NOT NULL,
  `previous_assessment_id` int DEFAULT NULL,
  `scheduled_date` date DEFAULT NULL,
  `completed_date` date DEFAULT NULL,
  `status` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT 'Scheduled',
  PRIMARY KEY (`reassessment_id`),
  KEY `third_party_id` (`third_party_id`),
  KEY `previous_assessment_id` (`previous_assessment_id`),
  CONSTRAINT `reassessment_ibfk_1` FOREIGN KEY (`third_party_id`) REFERENCES `ThirdParty` (`third_party_id`),
  CONSTRAINT `reassessment_ibfk_2` FOREIGN KEY (`previous_assessment_id`) REFERENCES `Assessment` (`assessment_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Response`
--

DROP TABLE IF EXISTS `Response`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Response` (
  `response_id` int NOT NULL AUTO_INCREMENT,
  `instance_id` int NOT NULL,
  `question_id` int NOT NULL,
  `response_value` text COLLATE utf8mb4_unicode_ci,
  `selected_option_id` int DEFAULT NULL,
  `submitted_by` int DEFAULT NULL,
  `last_updated` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`response_id`),
  KEY `instance_id` (`instance_id`),
  KEY `question_id` (`question_id`),
  KEY `selected_option_id` (`selected_option_id`),
  KEY `submitted_by` (`submitted_by`),
  CONSTRAINT `response_ibfk_1` FOREIGN KEY (`instance_id`) REFERENCES `QuestionnaireInstance` (`instance_id`) ON DELETE CASCADE,
  CONSTRAINT `response_ibfk_2` FOREIGN KEY (`question_id`) REFERENCES `Question` (`question_id`),
  CONSTRAINT `response_ibfk_3` FOREIGN KEY (`selected_option_id`) REFERENCES `QuestionOption` (`option_id`),
  CONSTRAINT `response_ibfk_4` FOREIGN KEY (`submitted_by`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Review`
--

DROP TABLE IF EXISTS `Review`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Review` (
  `review_id` int NOT NULL AUTO_INCREMENT,
  `instance_id` int NOT NULL,
  `reviewer_id` int NOT NULL,
  `review_status` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT 'Pending',
  `review_date` datetime DEFAULT NULL,
  PRIMARY KEY (`review_id`),
  KEY `instance_id` (`instance_id`),
  KEY `reviewer_id` (`reviewer_id`),
  CONSTRAINT `review_ibfk_1` FOREIGN KEY (`instance_id`) REFERENCES `QuestionnaireInstance` (`instance_id`) ON DELETE CASCADE,
  CONSTRAINT `review_ibfk_2` FOREIGN KEY (`reviewer_id`) REFERENCES `User` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `RiskScore`
--

DROP TABLE IF EXISTS `RiskScore`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `RiskScore` (
  `risk_score_id` int NOT NULL AUTO_INCREMENT,
  `assessment_id` int NOT NULL,
  `score` decimal(10,2) DEFAULT NULL,
  `risk_tier` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `rationale` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`risk_score_id`),
  KEY `assessment_id` (`assessment_id`),
  CONSTRAINT `riskscore_ibfk_1` FOREIGN KEY (`assessment_id`) REFERENCES `Assessment` (`assessment_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `Section`
--

DROP TABLE IF EXISTS `Section`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `Section` (
  `section_id` int NOT NULL AUTO_INCREMENT,
  `template_id` int NOT NULL,
  `section_name` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` text COLLATE utf8mb4_unicode_ci,
  `display_order` int DEFAULT NULL,
  `weight` decimal(5,2) DEFAULT NULL,
  PRIMARY KEY (`section_id`),
  KEY `template_id` (`template_id`),
  CONSTRAINT `section_ibfk_1` FOREIGN KEY (`template_id`) REFERENCES `QuestionnaireTemplate` (`template_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `ThirdParty`
--

DROP TABLE IF EXISTS `ThirdParty`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `ThirdParty` (
  `third_party_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `category` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `contact_information` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'Active',
  PRIMARY KEY (`third_party_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `User`
--

DROP TABLE IF EXISTS `User`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `User` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `role` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'Active',
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-09-27 14:56:42
