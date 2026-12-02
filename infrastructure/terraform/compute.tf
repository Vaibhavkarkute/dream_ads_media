resource "aws_ecr_repository" "backend" {
  name = "${var.project}-backend"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration { encryption_type = "AES256" }
}
resource "aws_ecr_repository" "frontend" {
  name = "${var.project}-frontend"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration { encryption_type = "AES256" }
}
resource "aws_cloudwatch_log_group" "app" {
  name = "/ecs/${var.project}-${var.environment}"
  retention_in_days = 30
  tags = var.tags
}
resource "aws_ecs_cluster" "main" {
  name = "${var.project}-${var.environment}-cluster"
  setting {
    name = "containerInsights"
    value = "enabled"
  }
  tags = var.tags
}
