# DreamsAdverstings AWS foundation — root module entry point.
#
# Resources are split by concern; this file intentionally declares nothing so the
# module has exactly one terraform/provider block and one definition per resource:
#   versions.tf   terraform + AWS provider requirements, provider config, AZ lookup
#   variables.tf  inputs (aws_region, environment, project, CIDRs, DB sizing, upload origins)
#   vpc.tf        VPC, public/private subnets, IGW, NAT, route tables
#   security.tf   application and database security groups
#   rds.tf        PostgreSQL RDS instance and subnet group
#   s3.tf         private media bucket (versioning, SSE, public-access block, CORS, lifecycle)
#   secrets.tf    Secrets Manager secret metadata
#   compute.tf    ECR repositories, CloudWatch log group, ECS cluster
#   backend.tf    remote state backend (configured with -backend-config at init)
#   outputs.tf    exported identifiers
#
# A previous version of this file redeclared the terraform/provider blocks, the
# aws_region/environment variables, a second media bucket, and ECR repositories and an
# ECS cluster with the same names as compute.tf, which made `terraform init/validate`
# fail and `apply` collide. Those duplicates were removed; compute.tf and s3.tf are canonical.
