resource "aws_security_group" "application" {
  name = "${var.project}-${var.environment}-application"
  description = "Application task network policy; ingress is attached to a reviewed load balancer rule."
  vpc_id = aws_vpc.main.id
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_security_group" "database" {
  name = "${var.project}-${var.environment}-database"
  description = "PostgreSQL only from application tasks"
  vpc_id = aws_vpc.main.id
  ingress {
    from_port = 5432
    to_port = 5432
    protocol = "tcp"
    security_groups = [aws_security_group.application.id]
  }
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
