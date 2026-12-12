-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: attendance
-- ------------------------------------------------------
-- Server version	8.0.46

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
-- Table structure for table `admin_users`
--

DROP TABLE IF EXISTS `admin_users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `admin_users` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `role` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `branch_id` int DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `must_change_password` tinyint(1) NOT NULL DEFAULT '0',
  `last_login_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `mobile` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `allowed_branch_ids` json DEFAULT NULL,
  `allowed_category_ids` json DEFAULT NULL,
  `permissions` json DEFAULT NULL,
  `created_by_id` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_admin_users_email` (`email`),
  KEY `fk_admin_branch` (`branch_id`),
  CONSTRAINT `fk_admin_branch` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `admin_users`
--

LOCK TABLES `admin_users` WRITE;
/*!40000 ALTER TABLE `admin_users` DISABLE KEYS */;
INSERT INTO `admin_users` VALUES (1,'Super Admin','admin@autoriders.in','$2b$12$6.3MlUlwLsOWBSwxzbyqp.z8gYDljnyDcXvMdzktXiu3ALDVw/V/m','super_admin',NULL,1,0,'2026-12-10 03:49:55','2026-10-09 16:00:13',NULL,'[]','[]','{\"can_export\": true, \"can_edit_shifts\": true, \"can_view_shifts\": true, \"can_edit_drivers\": true, \"can_view_drivers\": true, \"can_manage_admins\": true, \"can_edit_categories\": true, \"can_view_categories\": true}',NULL),(2,'poorva sawant','intern2@rentcarindia.com','$2b$12$C7ilDA5ccEfv3z4ctDoc8u/NOz3FF/4vJtn4W1cIug9pfgl9HkpZi','branch_admin',3,1,0,'2026-11-03 06:00:18','2026-11-03 05:59:52','9773103344','[3]','null','{\"can_export\": true, \"can_edit_shifts\": true, \"can_view_shifts\": true, \"can_edit_drivers\": true, \"can_view_drivers\": true, \"can_manage_admins\": true, \"can_edit_attendance\": true, \"can_edit_categories\": true, \"can_view_attendance\": true, \"can_view_categories\": true}',1),(3,'Harsh','intern1@rentcarindia.com','$2b$12$Iw5NhIE4vFuoMcOwRrWTnOJrsdm2TrKu1SJJ6WpkXOUr6CbeQcs3K','branch_admin',4,1,0,'2026-11-03 06:27:29','2026-11-03 06:09:03',NULL,'[4]','null','{\"can_export\": true, \"can_edit_shifts\": true, \"can_view_shifts\": true, \"can_edit_drivers\": true, \"can_view_drivers\": true, \"can_manage_admins\": true, \"can_edit_attendance\": true, \"can_edit_categories\": true, \"can_view_attendance\": true, \"can_view_categories\": true}',1),(4,'Test Operator','operator_test@autoriders.in','mock','operator',NULL,1,0,NULL,'2026-11-03 09:01:35','9888888888',NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `admin_users` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `alembic_version`
--

DROP TABLE IF EXISTS `alembic_version`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `alembic_version` (
  `version_num` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`version_num`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `alembic_version`
--

LOCK TABLES `alembic_version` WRITE;
/*!40000 ALTER TABLE `alembic_version` DISABLE KEYS */;
INSERT INTO `alembic_version` VALUES ('c3d4e5f6a7b8');
/*!40000 ALTER TABLE `alembic_version` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `allowance_types`
--

DROP TABLE IF EXISTS `allowance_types`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `allowance_types` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `is_taxable` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_allowance_code` (`code`)
) ENGINE=InnoDB AUTO_INCREMENT=15 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `allowance_types`
--

LOCK TABLES `allowance_types` WRITE;
/*!40000 ALTER TABLE `allowance_types` DISABLE KEYS */;
INSERT INTO `allowance_types` VALUES (1,'MOBILE','Mobile Allowance',1,1),(2,'OUTSTATION','Outstation Driver Allowance',1,1),(3,'BONUS','Bonus',1,1),(4,'TRAVEL','Travel Allowance',0,1),(5,'CLEANING','Cleaning Allowance',0,1),(6,'STR','STR Allowance',1,1),(7,'OTHER','Other Allowance',1,1);
/*!40000 ALTER TABLE `allowance_types` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `attendance_master`
--

DROP TABLE IF EXISTS `attendance_master`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `attendance_master` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `branch_id` int DEFAULT NULL,
  `date` date NOT NULL,
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `updated_by` int DEFAULT NULL,
  `updated_at` datetime NOT NULL,
  `note` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `worked_on_offday` tinyint(1) NOT NULL DEFAULT '0',
  `auto_marked` tinyint(1) NOT NULL DEFAULT '0',
  `evaluated_at` datetime DEFAULT NULL,
  `locked_by_override` tinyint(1) NOT NULL DEFAULT '0',
  `allowance_amount` float DEFAULT '0',
  `allowance_details` json DEFAULT NULL,
  `is_flagged` tinyint(1) NOT NULL DEFAULT '0',
  `flag_mask` smallint unsigned NOT NULL DEFAULT '0',
  `duty_hours_worked` float NOT NULL DEFAULT '0',
  `overtime_hours` float NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_attendance_day_driver_date` (`driver_id`,`date`),
  KEY `updated_by` (`updated_by`),
  KEY `idx_attendance_day_driver_date` (`driver_id`,`date`),
  KEY `idx_attendance_day_date` (`date`),
  KEY `idx_att_day_date_status` (`date`,`status`),
  KEY `idx_master_branch_date_status` (`branch_id`,`date`,`status`,`is_flagged`),
  CONSTRAINT `attendance_master_ibfk_1` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`) ON DELETE CASCADE,
  CONSTRAINT `attendance_master_ibfk_2` FOREIGN KEY (`updated_by`) REFERENCES `admin_users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `attendance_master`
--

LOCK TABLES `attendance_master` WRITE;
/*!40000 ALTER TABLE `attendance_master` DISABLE KEYS */;
INSERT INTO `attendance_master` VALUES (5,1,2,'2026-11-03','review',1,'2026-11-03 08:54:49','Review: SHORT_HOURS',0,1,'2026-11-03 08:54:49',0,0,'[]',0,0,0,0),(6,5,3,'2026-11-03','review',NULL,'2026-11-03 07:05:50','Review: SHORT_HOURS',0,1,'2026-11-03 07:05:50',0,0,'[]',0,0,0,0),(7,6,4,'2026-11-03','review',NULL,'2026-11-03 07:03:31','Review: SHORT_HOURS',0,1,'2026-11-03 07:03:31',0,0,'[]',0,0,0,0),(8,2,2,'2026-11-03','review',NULL,'2026-11-03 07:05:50','Review: SHORT_HOURS',0,1,'2026-11-03 07:05:50',0,0,'[]',0,0,0,0),(9,4,3,'2026-11-03','unmarked',NULL,'2026-11-03 07:05:50','On Duty',0,0,'2026-11-03 07:05:50',0,0,'[]',0,0,0,0);
/*!40000 ALTER TABLE `attendance_master` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `audit_log`
--

DROP TABLE IF EXISTS `audit_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `audit_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `admin_id` int DEFAULT NULL,
  `action` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `target_type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `target_id` bigint DEFAULT NULL,
  `details` json DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_audit_admin` (`admin_id`),
  CONSTRAINT `fk_audit_admin` FOREIGN KEY (`admin_id`) REFERENCES `admin_users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=44 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `audit_log`
--

LOCK TABLES `audit_log` WRITE;
/*!40000 ALTER TABLE `audit_log` DISABLE KEYS */;
INSERT INTO `audit_log` VALUES (1,1,'CATEGORIES_CLEARED_AND_RESET','category',NULL,'{\"branches_seeded\": 0, \"total_categories\": 0}','2026-11-02 10:12:19'),(2,1,'BRANCH_CREATED','branch',2,'{\"name\": \"MUMBAI\"}','2026-11-02 11:43:04'),(3,1,'CATEGORY_CREATED','category',2,'{\"name\": \"STR- EXXON\", \"type\": \"STR\", \"branch_id\": 2}','2026-11-02 11:44:27'),(4,1,'CATEGORY_UPDATED','category',2,'{\"new_name\": \"STR- EXXON\", \"old_name\": \"STR- EXXON\", \"is_active\": true}','2026-11-02 11:44:52'),(5,1,'CATEGORY_UPDATED','category',2,'{\"new_name\": \"STR- EXXON\", \"old_name\": \"STR- EXXON\", \"is_active\": true}','2026-11-02 11:45:53'),(6,1,'CATEGORY_UPDATED','category',2,'{\"new_name\": \"STR- EXXON\", \"old_name\": \"STR- EXXON\", \"is_active\": true}','2026-11-02 11:46:18'),(7,1,'DRIVER_CREATED','driver',1,'{\"name\": \"AAKASH RATHOD\", \"mobile\": \"8401119949\", \"branch_id\": 2}','2026-11-02 12:06:45'),(8,1,'DRIVER_CREATED','driver',2,'{\"name\": \"ABDUL AKABARBASHA NADAF\", \"mobile\": \"7829539006\", \"branch_id\": 2}','2026-11-02 12:11:59'),(9,1,'DRIVER_UPDATED','driver',2,'{\"name\": \"ABDUL AKABARBASHA NADAF\", \"mobile\": \"7829539006\", \"branch_id\": 2, \"default_category\": \"STR- EXXON\", \"default_duty_hours\": 8.0}','2026-11-02 12:12:39'),(10,1,'DRIVER_CREATED','driver',3,'{\"name\": \"ABDUL KALAM ALI RAJA SHAIKH\", \"mobile\": \"8454894059\", \"branch_id\": 2}','2026-11-02 12:14:17'),(11,1,'CATEGORY_UPDATED','category',2,'{\"new_name\": \"STR- EXXON\", \"old_name\": \"STR- EXXON\", \"is_active\": true}','2026-11-03 04:45:00'),(12,1,'DRIVER_PASSWORD_RESET','driver',1,'null','2026-11-03 04:46:36'),(13,1,'DRIVER_PASSWORD_RESET','driver',1,'null','2026-11-03 05:22:57'),(14,1,'DRIVER_PASSWORD_RESET','driver',2,'null','2026-11-03 05:29:41'),(15,1,'BRANCH_CREATED','branch',3,'{\"name\": \"GOA\"}','2026-11-03 05:31:24'),(16,1,'CATEGORY_CREATED','category',3,'{\"name\": \"Corporate\", \"type\": \"Corporate\", \"branch_id\": 3}','2026-11-03 05:31:40'),(17,1,'DRIVER_CREATED','driver',4,'{\"name\": \"ABHIJEET GUPTA\", \"mobile\": \"8291535168\", \"branch_id\": 3}','2026-11-03 05:34:20'),(18,1,'CATEGORY_CREATED','category',4,'{\"name\": \"STR- EXXON\", \"type\": \"STR\", \"branch_id\": 3}','2026-11-03 05:35:33'),(19,1,'DRIVER_PASSWORD_RESET','driver',1,'null','2026-11-03 05:38:15'),(20,1,'DRIVER_PASSWORD_RESET','driver',2,'null','2026-11-03 05:46:17'),(21,1,'DRIVER_CREATED','driver',5,'{\"name\": \"ABHISHEK THORAT\", \"mobile\": \"9699159587\", \"branch_id\": 3}','2026-11-03 05:50:03'),(22,1,'DRIVER_PASSWORD_RESET','driver',5,'null','2026-11-03 05:53:49'),(23,1,'ADMIN_CREATED','admin',2,'{\"name\": \"poorva sawant\", \"role\": \"branch_admin\", \"email\": \"intern2@rentcarindia.com\"}','2026-11-03 05:59:52'),(24,1,'ADMIN_PASSWORD_RESET','admin',2,'{\"name\": \"poorva sawant\", \"email\": \"intern2@rentcarindia.com\"}','2026-11-03 05:59:59'),(25,2,'ADMIN_PASSWORD_CHANGED','admin',2,'null','2026-11-03 06:01:04'),(26,1,'BRANCH_CREATED','branch',4,'{\"name\": \"BANGALORE\"}','2026-11-03 06:07:40'),(27,1,'ADMIN_CREATED','admin',3,'{\"name\": \"Harsh\", \"role\": \"branch_admin\", \"email\": \"intern1@rentcarindia.com\"}','2026-11-03 06:09:03'),(28,1,'ADMIN_PASSWORD_RESET','admin',3,'{\"name\": \"Harsh\", \"email\": \"intern1@rentcarindia.com\"}','2026-11-03 06:09:17'),(29,3,'ADMIN_PASSWORD_CHANGED','admin',3,'null','2026-11-03 06:11:36'),(30,3,'CATEGORY_CREATED','category',5,'{\"name\": \"STR- BOM\", \"type\": \"STR\", \"branch_id\": 4}','2026-11-03 06:15:39'),(31,3,'DRIVER_CREATED','driver',6,'{\"name\": \"AJAY KUMAR\", \"mobile\": \"9372525572\", \"branch_id\": 4}','2026-11-03 06:16:32'),(32,1,'ADMIN_PASSWORD_RESET','admin',3,'{\"name\": \"Harsh\", \"email\": \"intern1@rentcarindia.com\"}','2026-11-03 06:27:05'),(33,3,'ADMIN_PASSWORD_CHANGED','admin',3,'null','2026-11-03 06:28:00'),(34,1,'attendance.mark_day','attendance_day',1,'{\"date\": \"2026-11-03\", \"note\": null, \"driver_id\": 1, \"new_status\": \"present\", \"old_status\": \"review\", \"driver_name\": \"AAKASH RATHOD\"}','2026-11-03 07:19:22'),(43,1,'DRIVER_CREATED','driver',7,'{\"name\": \"DEMO\", \"mobile\": \"8104455093\", \"branch_id\": 4}','2026-12-10 06:52:20');
/*!40000 ALTER TABLE `audit_log` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `branches`
--

DROP TABLE IF EXISTS `branches`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `branches` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `state` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `branches`
--

LOCK TABLES `branches` WRITE;
/*!40000 ALTER TABLE `branches` DISABLE KEYS */;
INSERT INTO `branches` VALUES (2,'MUMBAI','MAHARASHTRA',1),(3,'GOA',NULL,1),(4,'BANGALORE','KARNATAKA',1);
/*!40000 ALTER TABLE `branches` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `driver_leave`
--

DROP TABLE IF EXISTS `driver_leave`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `driver_leave` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `leave_type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'casual',
  `from_date` date NOT NULL,
  `to_date` date NOT NULL,
  `days` decimal(4,1) NOT NULL DEFAULT '1.0',
  `duration_type` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'full_day',
  `status` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'approved',
  `reason` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `approved_by` int DEFAULT NULL,
  `approved_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `approved_by` (`approved_by`),
  KEY `idx_attendance_leaves_driver_date` (`driver_id`),
  KEY `idx_driver_leave_range` (`driver_id`,`from_date`,`to_date`),
  CONSTRAINT `driver_leave_ibfk_1` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`) ON DELETE CASCADE,
  CONSTRAINT `driver_leave_ibfk_2` FOREIGN KEY (`approved_by`) REFERENCES `admin_users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `driver_leave`
--

LOCK TABLES `driver_leave` WRITE;
/*!40000 ALTER TABLE `driver_leave` DISABLE KEYS */;
/*!40000 ALTER TABLE `driver_leave` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `driver_loans`
--

DROP TABLE IF EXISTS `driver_loans`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `driver_loans` (
  `id` int NOT NULL AUTO_INCREMENT,
  `loan_code` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `driver_id` int NOT NULL,
  `principal` decimal(12,2) NOT NULL,
  `interest_rate` decimal(5,2) NOT NULL DEFAULT '0.00',
  `installments` int NOT NULL,
  `monthly_emi` decimal(10,2) NOT NULL,
  `repaid_amount` decimal(12,2) NOT NULL DEFAULT '0.00',
  `balance_amount` decimal(12,2) NOT NULL,
  `granter_1_driver_id` int DEFAULT NULL,
  `granter_2_driver_id` int DEFAULT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'ACTIVE',
  `disbursed_at` date DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_loan_code` (`loan_code`),
  KEY `fk_loan_driver` (`driver_id`),
  CONSTRAINT `fk_loan_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `driver_loans`
--

LOCK TABLES `driver_loans` WRITE;
/*!40000 ALTER TABLE `driver_loans` DISABLE KEYS */;
/*!40000 ALTER TABLE `driver_loans` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `drivers`
--

DROP TABLE IF EXISTS `drivers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `drivers` (
  `id` int NOT NULL AUTO_INCREMENT,
  `login_id` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `name` varchar(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `default_category` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `branch_id` int DEFAULT NULL,
  `mobile` varchar(15) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `must_change_password` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `source_company` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `token_version` int NOT NULL DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `ride_category_id` int DEFAULT NULL,
  `ride_category` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `employment_type` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'regular',
  PRIMARY KEY (`id`),
  KEY `idx_drivers_name` (`name`),
  KEY `idx_drivers_branch_active` (`branch_id`,`is_active`),
  KEY `idx_drivers_ride_category_id` (`ride_category_id`),
  KEY `idx_drivers_mobile` (`mobile`),
  KEY `idx_drivers_login_id` (`login_id`),
  CONSTRAINT `fk_driver_branch` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `drivers`
--

LOCK TABLES `drivers` WRITE;
/*!40000 ALTER TABLE `drivers` DISABLE KEYS */;
INSERT INTO `drivers` VALUES (1,'8401119949','AAKASH RATHOD','STR- EXXON',2,'8401119949','$2b$12$sX4StIYAB8tLh8LJwVPRUO3TTCtY2tbUZFNDfG.1fNDHfXbK4cdJe',0,1,NULL,5,'2026-11-02 12:06:45',2,'STR- EXXON','regular'),(2,'7829539006','ABDUL AKABARBASHA NADAF','STR- EXXON',2,'7829539006','$2b$12$CzxfmNAILGSOERfpT0akCe4RGs9M3UFIDymuMmF3.wwqaGlZ5ZWOW',0,1,NULL,4,'2026-11-02 12:11:59',2,'STR- EXXON','regular'),(3,'8454894059','ABDUL KALAM ALI RAJA SHAIKH','STR- EXXON',2,'8454894059','$2b$12$NyG7YuhKmdvUqhnkUx/8UuQHxE4RJR5eCugAHbSpmi2bxD4UdUgBC',1,1,NULL,0,'2026-11-02 12:14:17',2,'STR- EXXON','regular'),(4,'8291535168','ABHIJEET GUPTA','STR- EXXON',3,'8291535168','$2b$12$3QgSqJGI0Rpg8vY1BXeDIOa1J0E1bAUFe5EhcHDCYLWnuBfjvnFQ.',0,1,NULL,2,'2026-11-03 05:34:20',2,'STR- EXXON','regular'),(5,'9699159587','ABHISHEK THORAT','Corporate',3,'9699159587','$2b$12$UpDj6Y1SMnWgZCbPqcxJQu53Tb/RawAnpM2RdYzju5j9ZKpBqwuVe',0,1,NULL,3,'2026-11-03 05:50:03',3,'Corporate','regular'),(6,'9372525572','AJAY KUMAR','STR- BOM',4,'9372525572','$2b$12$rjrrrSOWcTQJIVaw5GQJiOSZNo4q9acZf8bJgMuNIU7K9LXH.WVpi',0,1,NULL,0,'2026-11-03 06:16:32',5,'STR- BOM','regular'),(7,'8104455093','DEMO','STR- BOM',4,'8104455093','$2b$12$kLJCl0Bogj0Qj9/ludUKMuMxUXQ2xggfjlP9c6Hk9Hr5Dol9Zi11G',0,1,NULL,0,'2026-12-10 06:52:20',5,'STR- BOM','regular');
/*!40000 ALTER TABLE `drivers` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `employee_profiles`
--

DROP TABLE IF EXISTS `employee_profiles`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `employee_profiles` (
  `driver_id` int NOT NULL,
  `dob` date DEFAULT NULL,
  `doj` date DEFAULT NULL,
  `leaving_date` date DEFAULT NULL,
  `gender` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `is_disabled` tinyint(1) NOT NULL DEFAULT '0',
  `esic_is_eligible` tinyint(1) NOT NULL DEFAULT '0',
  `esic_active_until` int DEFAULT NULL,
  `dl_number` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `dl_expiry` date DEFAULT NULL,
  `pan_number_enc` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `bank_name` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `bank_account_no_enc` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `bank_ifsc` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `pf_number_enc` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`driver_id`),
  CONSTRAINT `fk_emp_profile_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `employee_profiles`
--

LOCK TABLES `employee_profiles` WRITE;
/*!40000 ALTER TABLE `employee_profiles` DISABLE KEYS */;
INSERT INTO `employee_profiles` VALUES (1,'1990-01-27',NULL,NULL,NULL,0,0,NULL,'frcrgg','2029-11-24',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(2,'1990-01-27',NULL,NULL,NULL,0,0,NULL,'harsh','2029-11-24',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(3,NULL,NULL,NULL,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(4,'1990-01-27',NULL,NULL,NULL,0,0,NULL,'ffyauto','2029-11-24',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(5,'1990-01-27',NULL,NULL,NULL,0,0,NULL,'rtgdd','2029-11-24',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(6,'2006-01-04',NULL,NULL,NULL,0,0,NULL,'tey748gw6','2031-11-05',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27'),(7,'1990-01-04',NULL,NULL,NULL,0,0,NULL,'MH022026ABSVJS','2032-12-30',NULL,NULL,NULL,NULL,NULL,'2026-12-10 15:38:27');
/*!40000 ALTER TABLE `employee_profiles` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `final_settlements`
--

DROP TABLE IF EXISTS `final_settlements`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `final_settlements` (
  `id` int NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `leaving_date` date NOT NULL,
  `settlement_date` date DEFAULT NULL,
  `earned_salary` decimal(12,2) NOT NULL DEFAULT '0.00',
  `gratuity` decimal(12,2) NOT NULL DEFAULT '0.00',
  `leave_encashment` decimal(12,2) NOT NULL DEFAULT '0.00',
  `deductions` decimal(12,2) NOT NULL DEFAULT '0.00',
  `net_pay` decimal(12,2) NOT NULL DEFAULT '0.00',
  `is_locked` tinyint(1) NOT NULL DEFAULT '0',
  `processed_by` int DEFAULT NULL,
  `processed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_fs_driver` (`driver_id`),
  CONSTRAINT `fk_fs_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `final_settlements`
--

LOCK TABLES `final_settlements` WRITE;
/*!40000 ALTER TABLE `final_settlements` DISABLE KEYS */;
/*!40000 ALTER TABLE `final_settlements` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `holiday_list`
--

DROP TABLE IF EXISTS `holiday_list`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `holiday_list` (
  `id` int NOT NULL AUTO_INCREMENT,
  `date` date NOT NULL,
  `name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `branch_id` int NOT NULL DEFAULT '0',
  `category_scope` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'ALL',
  `is_national` tinyint(1) NOT NULL DEFAULT '0',
  `created_by` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_holiday_date_branch_cat` (`date`,`branch_id`,`category_scope`),
  KEY `branch_id` (`branch_id`),
  KEY `idx_attendance_holidays_date` (`date`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `holiday_list`
--

LOCK TABLES `holiday_list` WRITE;
/*!40000 ALTER TABLE `holiday_list` DISABLE KEYS */;
INSERT INTO `holiday_list` VALUES (1,'2026-10-02','Gandhi Jayanti',0,'ALL',0,NULL);
/*!40000 ALTER TABLE `holiday_list` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `loan_repayment_schedule`
--

DROP TABLE IF EXISTS `loan_repayment_schedule`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `loan_repayment_schedule` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `loan_id` int NOT NULL,
  `installment_no` int NOT NULL,
  `due_month` int NOT NULL,
  `deduction_date` date DEFAULT NULL,
  `principal_paid` decimal(10,2) NOT NULL DEFAULT '0.00',
  `interest_paid` decimal(10,2) NOT NULL DEFAULT '0.00',
  `total_emi` decimal(10,2) NOT NULL,
  `remaining_balance` decimal(12,2) NOT NULL,
  `payroll_run_id` int DEFAULT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'SCHEDULED',
  PRIMARY KEY (`id`),
  KEY `idx_lrs_loan` (`loan_id`,`due_month`),
  CONSTRAINT `fk_lrs_loan` FOREIGN KEY (`loan_id`) REFERENCES `driver_loans` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `loan_repayment_schedule`
--

LOCK TABLES `loan_repayment_schedule` WRITE;
/*!40000 ALTER TABLE `loan_repayment_schedule` DISABLE KEYS */;
/*!40000 ALTER TABLE `loan_repayment_schedule` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `outbox_events`
--

DROP TABLE IF EXISTS `outbox_events`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `outbox_events` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `aggregate_type` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `aggregate_id` bigint NOT NULL,
  `event_type` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `payload` json NOT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'PENDING',
  `retry_count` int NOT NULL DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `processed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_outbox_status_created` (`status`,`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `outbox_events`
--

LOCK TABLES `outbox_events` WRITE;
/*!40000 ALTER TABLE `outbox_events` DISABLE KEYS */;
/*!40000 ALTER TABLE `outbox_events` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_arrears`
--

DROP TABLE IF EXISTS `payroll_arrears`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_arrears` (
  `id` int NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `arrear_for_month` int NOT NULL,
  `payout_pay_month` int NOT NULL,
  `basic_diff` decimal(10,2) NOT NULL DEFAULT '0.00',
  `hra_diff` decimal(10,2) NOT NULL DEFAULT '0.00',
  `conv_diff` decimal(10,2) NOT NULL DEFAULT '0.00',
  `other_diff` decimal(10,2) NOT NULL DEFAULT '0.00',
  `grand_total` decimal(12,2) NOT NULL DEFAULT '0.00',
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'PENDING',
  PRIMARY KEY (`id`),
  KEY `fk_pa_driver` (`driver_id`),
  CONSTRAINT `fk_pa_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_arrears`
--

LOCK TABLES `payroll_arrears` WRITE;
/*!40000 ALTER TABLE `payroll_arrears` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_arrears` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_deduction_entries`
--

DROP TABLE IF EXISTS `payroll_deduction_entries`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_deduction_entries` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `run_id` int NOT NULL,
  `pay_month` int NOT NULL,
  `driver_id` int NOT NULL,
  `deduction_type` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `amount` decimal(10,2) NOT NULL DEFAULT '0.00',
  `reason` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_pde_run_driver` (`run_id`,`driver_id`),
  CONSTRAINT `fk_pde_run` FOREIGN KEY (`run_id`) REFERENCES `payroll_runs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_deduction_entries`
--

LOCK TABLES `payroll_deduction_entries` WRITE;
/*!40000 ALTER TABLE `payroll_deduction_entries` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_deduction_entries` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_extra_allowances`
--

DROP TABLE IF EXISTS `payroll_extra_allowances`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_extra_allowances` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `run_id` int NOT NULL,
  `pay_month` int NOT NULL,
  `driver_id` int NOT NULL,
  `allowance_code` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `amount` decimal(10,2) NOT NULL DEFAULT '0.00',
  `remarks` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_pea_run_driver` (`run_id`,`driver_id`),
  CONSTRAINT `fk_pea_run` FOREIGN KEY (`run_id`) REFERENCES `payroll_runs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_extra_allowances`
--

LOCK TABLES `payroll_extra_allowances` WRITE;
/*!40000 ALTER TABLE `payroll_extra_allowances` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_extra_allowances` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_groups`
--

DROP TABLE IF EXISTS `payroll_groups`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_groups` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `branch_id` int DEFAULT NULL,
  `category_id` int DEFAULT NULL,
  `pay_cycle_day` tinyint NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  KEY `fk_pg_branch` (`branch_id`),
  KEY `fk_pg_cat` (`category_id`),
  CONSTRAINT `fk_pg_branch` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `fk_pg_cat` FOREIGN KEY (`category_id`) REFERENCES `ride_categories` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_groups`
--

LOCK TABLES `payroll_groups` WRITE;
/*!40000 ALTER TABLE `payroll_groups` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_groups` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_lines`
--

DROP TABLE IF EXISTS `payroll_lines`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_lines` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `run_id` int NOT NULL,
  `pay_month` int NOT NULL,
  `driver_id` int NOT NULL,
  `branch_id` int NOT NULL,
  `ride_category_id` int DEFAULT NULL,
  `days_pay` decimal(5,2) NOT NULL DEFAULT '0.00',
  `att_gross_pay` decimal(12,2) NOT NULL DEFAULT '0.00',
  `extra_allowances_total` decimal(12,2) NOT NULL DEFAULT '0.00',
  `total_ot` decimal(12,2) NOT NULL DEFAULT '0.00',
  `total_gross_payout` decimal(12,2) NOT NULL DEFAULT '0.00',
  `total_deductions` decimal(12,2) NOT NULL DEFAULT '0.00',
  `net_pay` decimal(12,2) NOT NULL DEFAULT '0.00',
  `package_snapshot` json DEFAULT NULL,
  `attendance_snapshot` json DEFAULT NULL,
  `is_stopped` tinyint(1) NOT NULL DEFAULT '0',
  `is_manually_edited` tinyint(1) NOT NULL DEFAULT '0',
  `payment_status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'PENDING',
  `utr_reference` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_pl_run_driver` (`run_id`,`driver_id`),
  KEY `idx_pl_scope` (`run_id`,`branch_id`,`ride_category_id`),
  KEY `idx_pl_driver_month` (`driver_id`,`pay_month`),
  CONSTRAINT `fk_pl_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`),
  CONSTRAINT `fk_pl_run` FOREIGN KEY (`run_id`) REFERENCES `payroll_runs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_lines`
--

LOCK TABLES `payroll_lines` WRITE;
/*!40000 ALTER TABLE `payroll_lines` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_lines` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_runs`
--

DROP TABLE IF EXISTS `payroll_runs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_runs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `pay_month` int NOT NULL,
  `branch_id` int DEFAULT NULL,
  `payroll_group_id` int DEFAULT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'DRAFT',
  `total_drivers` int NOT NULL DEFAULT '0',
  `total_gross` decimal(14,2) NOT NULL DEFAULT '0.00',
  `total_deductions` decimal(14,2) NOT NULL DEFAULT '0.00',
  `total_net_pay` decimal(14,2) NOT NULL DEFAULT '0.00',
  `locked_by` int DEFAULT NULL,
  `locked_at` datetime DEFAULT NULL,
  `published_at` datetime DEFAULT NULL,
  `created_by` int DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_payroll_run_scope` (`pay_month`,`branch_id`,`payroll_group_id`),
  KEY `fk_pr_branch` (`branch_id`),
  KEY `fk_pr_group` (`payroll_group_id`),
  CONSTRAINT `fk_pr_branch` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`),
  CONSTRAINT `fk_pr_group` FOREIGN KEY (`payroll_group_id`) REFERENCES `payroll_groups` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_runs`
--

LOCK TABLES `payroll_runs` WRITE;
/*!40000 ALTER TABLE `payroll_runs` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_runs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `payroll_stage_log`
--

DROP TABLE IF EXISTS `payroll_stage_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payroll_stage_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `run_id` int NOT NULL,
  `from_stage` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `to_stage` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL,
  `admin_id` int DEFAULT NULL,
  `note` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_psl_run` (`run_id`),
  CONSTRAINT `fk_psl_run` FOREIGN KEY (`run_id`) REFERENCES `payroll_runs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payroll_stage_log`
--

LOCK TABLES `payroll_stage_log` WRITE;
/*!40000 ALTER TABLE `payroll_stage_log` DISABLE KEYS */;
/*!40000 ALTER TABLE `payroll_stage_log` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `persistent_sessions`
--

DROP TABLE IF EXISTS `persistent_sessions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `persistent_sessions` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_type` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL,
  `user_id` int NOT NULL,
  `token_hash` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `device_id` varchar(120) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `ip_address` varchar(45) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `expires_at` datetime NOT NULL,
  `revoked_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_persistent_token_hash` (`token_hash`),
  KEY `idx_persistent_user` (`user_type`,`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `persistent_sessions`
--

LOCK TABLES `persistent_sessions` WRITE;
/*!40000 ALTER TABLE `persistent_sessions` DISABLE KEYS */;
/*!40000 ALTER TABLE `persistent_sessions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `reimbursement_claims`
--

DROP TABLE IF EXISTS `reimbursement_claims`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `reimbursement_claims` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `claim_code` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `driver_id` int NOT NULL,
  `shift_id` bigint DEFAULT NULL,
  `expense_type` varchar(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  `bill_date` date NOT NULL,
  `claimed_amount` decimal(10,2) NOT NULL,
  `approved_amount` decimal(10,2) DEFAULT NULL,
  `ocr_extracted_amount` decimal(10,2) DEFAULT NULL,
  `ocr_status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'PENDING',
  `ocr_mismatch_flag` tinyint(1) NOT NULL DEFAULT '0',
  `receipt_object_key` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `image_sha256` char(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `payout_pay_month` int DEFAULT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'PENDING',
  `approved_by` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_claim_code` (`claim_code`),
  UNIQUE KEY `uq_claim_image_sha256` (`image_sha256`),
  KEY `fk_rc_driver` (`driver_id`),
  CONSTRAINT `fk_rc_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `reimbursement_claims`
--

LOCK TABLES `reimbursement_claims` WRITE;
/*!40000 ALTER TABLE `reimbursement_claims` DISABLE KEYS */;
/*!40000 ALTER TABLE `reimbursement_claims` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `ride_categories`
--

DROP TABLE IF EXISTS `ride_categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `ride_categories` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `type` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'Corporate',
  `branch_id` int DEFAULT NULL,
  `reporting_from` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `reporting_to` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `working_hours_display` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `allowances` json DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_branch_category` (`branch_id`,`name`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ride_categories`
--

LOCK TABLES `ride_categories` WRITE;
/*!40000 ALTER TABLE `ride_categories` DISABLE KEYS */;
INSERT INTO `ride_categories` VALUES (2,'STR- EXXON',1,'STR',2,'09:00','18:00','9 h 00 m','[{\"id\": \"1\", \"name\": \"Dinner\", \"amount\": 150.0, \"toTime\": \"11:00\", \"fromTime\": \"10:00\"}]'),(3,'Corporate',1,'Corporate',3,NULL,NULL,'9','[{\"id\": \"1\", \"name\": \"Dinner\", \"amount\": 150.0, \"toTime\": \"23:00\", \"fromTime\": \"21:00\"}]'),(4,'STR- EXXON',1,'STR',3,'09:00','18:00','9 h 00 m','[{\"id\": \"1\", \"name\": \"Dinner\", \"amount\": 150.0, \"toTime\": \"23:00\", \"fromTime\": \"21:00\"}]'),(5,'STR- BOM',1,'STR',4,'08:00','16:00','8 h 00 m','[{\"id\": \"1\", \"name\": \"Dinner\", \"amount\": 142.0, \"toTime\": \"12:00\", \"fromTime\": \"11:46\"}, {\"id\": \"1793686496403\", \"name\": \"Night\", \"amount\": 200.0, \"toTime\": \"12:15\", \"fromTime\": \"11:50\"}]');
/*!40000 ALTER TABLE `ride_categories` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `salary_holds`
--

DROP TABLE IF EXISTS `salary_holds`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `salary_holds` (
  `id` int NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `effective_pay_month` int NOT NULL,
  `reason` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `status` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'HELD',
  `added_by` int DEFAULT NULL,
  `added_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `resumed_by` int DEFAULT NULL,
  `resumed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_sh_driver` (`driver_id`),
  CONSTRAINT `fk_sh_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `salary_holds`
--

LOCK TABLES `salary_holds` WRITE;
/*!40000 ALTER TABLE `salary_holds` DISABLE KEYS */;
/*!40000 ALTER TABLE `salary_holds` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `shift_punches`
--

DROP TABLE IF EXISTS `shift_punches`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `shift_punches` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `driver_id` int NOT NULL,
  `branch_id` int DEFAULT NULL,
  `business_date` date NOT NULL,
  `shift_no` smallint NOT NULL,
  `punch_in_at` datetime NOT NULL,
  `punch_out_at` datetime DEFAULT NULL,
  `in_lat` decimal(9,6) DEFAULT NULL,
  `in_lng` decimal(9,6) DEFAULT NULL,
  `in_accuracy_m` float DEFAULT NULL,
  `in_is_mocked` tinyint(1) NOT NULL DEFAULT '0',
  `in_flagged` tinyint(1) NOT NULL DEFAULT '0',
  `out_lat` decimal(9,6) DEFAULT NULL,
  `out_lng` decimal(9,6) DEFAULT NULL,
  `out_accuracy_m` float DEFAULT NULL,
  `out_is_mocked` tinyint(1) NOT NULL DEFAULT '0',
  `out_flagged` tinyint(1) NOT NULL DEFAULT '0',
  `status` enum('OPEN','CLOSED','ADJUSTED','AUTO_CLOSED','CANCELLED') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'OPEN',
  `category` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `version` int NOT NULL DEFAULT '1',
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_driver_day_shift` (`driver_id`,`business_date`,`shift_no`),
  KEY `idx_driver_date` (`driver_id`,`business_date`),
  KEY `idx_date` (`business_date`),
  KEY `idx_status` (`status`),
  KEY `ix_attendance_shifts_business_date` (`business_date`),
  KEY `ix_attendance_shifts_driver_id` (`driver_id`),
  KEY `ix_attendance_shifts_status` (`status`),
  KEY `idx_shifts_date_punch_in` (`business_date`,`punch_in_at`),
  KEY `idx_shifts_driver_status` (`driver_id`,`status`),
  KEY `idx_shifts_date_driver_status` (`business_date`,`driver_id`,`status`),
  KEY `idx_shifts_client_req_in` (`driver_id`),
  KEY `idx_shifts_client_req_out` (`driver_id`),
  KEY `idx_shift_branch_date` (`branch_id`,`business_date`,`status`),
  CONSTRAINT `fk_shift_driver` FOREIGN KEY (`driver_id`) REFERENCES `drivers` (`id`),
  CONSTRAINT `chk_shift_no` CHECK ((`shift_no` in (1,2)))
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `shift_punches`
--

LOCK TABLES `shift_punches` WRITE;
/*!40000 ALTER TABLE `shift_punches` DISABLE KEYS */;
INSERT INTO `shift_punches` VALUES (1,1,2,'2026-11-03',1,'2026-11-03 05:28:17','2026-11-03 05:39:16',19.090594,72.838022,14.322,0,0,19.090599,72.838012,13.092,0,0,'CLOSED','STR- EXXON',1,'2026-11-03 05:39:16'),(2,2,2,'2026-11-03',1,'2026-11-03 05:31:06','2026-11-03 05:47:09',19.090594,72.838029,14.029,0,0,19.090641,72.838009,13.347,0,0,'CLOSED','STR- EXXON',1,'2026-11-03 05:47:09'),(3,4,3,'2026-11-03',1,'2026-11-03 05:37:33',NULL,19.090587,72.838022,13.083,0,0,NULL,NULL,NULL,0,0,'OPEN','STR- EXXON',1,'2026-11-03 05:37:33'),(4,5,3,'2026-11-03',1,'2026-11-03 05:51:30','2026-11-03 05:54:46',19.090599,72.838023,13.362,0,0,19.090589,72.838006,12.899,0,0,'CLOSED','Corporate',1,'2026-11-03 05:54:46'),(5,6,4,'2026-11-03',1,'2026-11-03 06:18:56','2026-11-03 06:30:46',19.090596,72.838031,13.61,0,0,19.090586,72.838018,14.67,0,0,'CLOSED','STR- BOM',1,'2026-11-03 06:30:46');
/*!40000 ALTER TABLE `shift_punches` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Dumping routines for database 'attendance'
--
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-10 15:42:14


-- ============================================================
-- AutoRiders Privilege Users (Table-Level GRANT Isolation)
-- ============================================================
CREATE USER IF NOT EXISTS 'svc_operations'@'localhost' IDENTIFIED BY 'AutoRiders@Svc2026';
GRANT SELECT ON `attendance`.`branches` TO 'svc_operations'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`ride_categories` TO 'svc_operations'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`drivers` TO 'svc_operations'@'localhost';
GRANT SELECT ON `attendance`.`admin_users` TO 'svc_operations'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`shift_punches` TO 'svc_operations'@'localhost';
GRANT SELECT, INSERT ON `attendance`.`outbox_events` TO 'svc_operations'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`persistent_sessions` TO 'svc_operations'@'localhost';
GRANT INSERT ON `attendance`.`audit_log` TO 'svc_operations'@'localhost';

CREATE USER IF NOT EXISTS 'svc_attendance'@'localhost' IDENTIFIED BY 'AutoRiders@Svc2026';
GRANT SELECT ON `attendance`.`branches` TO 'svc_attendance'@'localhost';
GRANT SELECT ON `attendance`.`ride_categories` TO 'svc_attendance'@'localhost';
GRANT SELECT ON `attendance`.`drivers` TO 'svc_attendance'@'localhost';
GRANT SELECT ON `attendance`.`admin_users` TO 'svc_attendance'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`shift_punches` TO 'svc_attendance'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`attendance_master` TO 'svc_attendance'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`driver_leave` TO 'svc_attendance'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON `attendance`.`holiday_list` TO 'svc_attendance'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`outbox_events` TO 'svc_attendance'@'localhost';

CREATE USER IF NOT EXISTS 'svc_payroll'@'localhost' IDENTIFIED BY 'AutoRiders@Svc2026';
GRANT SELECT ON `attendance`.`branches` TO 'svc_payroll'@'localhost';
GRANT SELECT ON `attendance`.`ride_categories` TO 'svc_payroll'@'localhost';
GRANT SELECT ON `attendance`.`drivers` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`employee_profiles` TO 'svc_payroll'@'localhost';
GRANT SELECT ON `attendance`.`attendance_master` TO 'svc_payroll'@'localhost';
GRANT SELECT ON `attendance`.`driver_leave` TO 'svc_payroll'@'localhost';
GRANT SELECT ON `attendance`.`holiday_list` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`payroll_groups` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`allowance_types` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`payroll_runs` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`payroll_lines` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON `attendance`.`payroll_extra_allowances` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON `attendance`.`payroll_deduction_entries` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`driver_loans` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`loan_repayment_schedule` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`reimbursement_claims` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`salary_holds` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`payroll_arrears` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT, UPDATE ON `attendance`.`final_settlements` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT ON `attendance`.`payroll_stage_log` TO 'svc_payroll'@'localhost';
GRANT SELECT, INSERT ON `attendance`.`outbox_events` TO 'svc_payroll'@'localhost';

FLUSH PRIVILEGES;
