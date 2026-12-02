# Secret values are intentionally not created in Terraform state. Populate these
# Secrets Manager entries through the approved secret provisioning workflow.
resource "aws_secretsmanager_secret" "application" {
  name = "${var.project}/${var.environment}/application"
  recovery_window_in_days = 30
  tags = var.tags
}
resource "aws_secretsmanager_secret" "database" {
  name = "${var.project}/${var.environment}/database"
  recovery_window_in_days = 30
  tags = var.tags
}
