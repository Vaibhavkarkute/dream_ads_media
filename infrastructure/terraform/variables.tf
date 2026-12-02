variable "aws_region" {
  type = string
  default = "ap-south-1"
}
variable "environment" {
  type = string
  default = "production"
}
variable "project" {
  type = string
  default = "dreamsadverstings"
}
variable "vpc_cidr" {
  type = string
  default = "10.40.0.0/16"
}
variable "db_name" {
  type = string
  default = "dreamsadverstings"
}
variable "db_username" {
  type = string
  default = "dreams_app"
}
variable "db_instance_class" {
  type = string
  default = "db.t4g.small"
}
variable "db_engine_version" {
  type = string
  default = "16.4"
}
variable "db_backup_retention_days" {
  type = number
  default = 14
}
variable "public_subnet_cidrs" {
  type = list(string)
  default = ["10.40.0.0/20", "10.40.16.0/20"]
}
variable "private_subnet_cidrs" {
  type = list(string)
  default = ["10.40.32.0/20", "10.40.48.0/20"]
}
variable "container_port" {
  type = number
  default = 8000
}
variable "tags" {
  type = map(string)
  default = {}
}
variable "media_upload_origins" {
  description = "Exact browser origins allowed to upload directly to the private media bucket. Keep empty until the deployment origin is known."
  type        = list(string)
  default     = []
}
