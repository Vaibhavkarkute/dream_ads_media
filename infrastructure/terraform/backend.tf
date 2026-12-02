terraform {
  backend "s3" {}
}
# Configure with -backend-config; the state bucket and lock table must be pre-created.
# terraform init -backend-config="bucket=<unique-state-bucket>" \
#   -backend-config="key=dreamsadverstings/production/terraform.tfstate" \
#   -backend-config="region=ap-south-1" -backend-config="dynamodb_table=<state-lock-table>" \
#   -backend-config="encrypt=true"
