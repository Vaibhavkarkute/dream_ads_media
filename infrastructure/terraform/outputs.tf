output "vpc_id" { value = aws_vpc.main.id }
output "private_subnet_ids" { value = aws_subnet.private[*].id }
output "public_subnet_ids" { value = aws_subnet.public[*].id }
output "media_bucket" { value = aws_s3_bucket.media.bucket }
output "database_endpoint" { value = aws_db_instance.main.address }
output "database_secret_arn" { value = aws_db_instance.main.master_user_secret[0].secret_arn }
output "application_secret_arn" { value = aws_secretsmanager_secret.application.arn }
output "ecs_cluster_name" { value = aws_ecs_cluster.main.name }
