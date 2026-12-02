resource "aws_db_subnet_group" "main" {
  name = "${var.project}-${var.environment}"
  subnet_ids = aws_subnet.private[*].id
  tags = var.tags
}
resource "aws_db_instance" "main" {
  identifier = "${var.project}-${var.environment}"
  engine = "postgres"
  engine_version = var.db_engine_version
  instance_class = var.db_instance_class
  allocated_storage = 50
  max_allocated_storage = 200
  storage_encrypted = true
  db_name = var.db_name
  username = var.db_username
  manage_master_user_password = true
  multi_az = true
  publicly_accessible = false
  db_subnet_group_name = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.database.id]
  backup_retention_period = var.db_backup_retention_days
  deletion_protection = true
  auto_minor_version_upgrade = true
  copy_tags_to_snapshot = true
  skip_final_snapshot = false
  final_snapshot_identifier = "${var.project}-${var.environment}-final"
  tags = merge(var.tags, { Name = "${var.project}-${var.environment}-postgres" })
}
