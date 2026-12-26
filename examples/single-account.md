# Example: Scan a Single AWS Account

## Prerequisites

1. AWS CLI configured with a named profile
2. The profile must allow the actions in [Minimum IAM Permissions](#minimum-iam-permissions)
3. Python 3.10 or later

## Setup

```bash
# Verify your profile works
aws sts get-caller-identity --profile my-account

# Install from source (the package is not on PyPI)
git clone https://github.com/JIUNG9/aws-finops-toolkit.git
cd aws-finops-toolkit
pip install -e .
```

## Run a Full Scan

```bash
finops scan --profile my-account
```

This runs the 4 checks (`nat_gateway`, `unused_resources`, `elasticache_scheduling`, `s3_lifecycle`) in `us-east-1`. The profile's own region is not read; use `--region` to scan another one.

## Run Specific Checks Only

```bash
# Just ElastiCache and unused resources
finops scan --profile my-account --checks elasticache_scheduling,unused_resources

# Just NAT Gateway check
finops scan --profile my-account --checks nat_gateway
```

## Specify a Region

```bash
finops scan --profile my-account --region us-west-2
```

## Save Results and Generate a Report

```bash
# Save scan results to JSON
finops scan --profile my-account --output scan-results.json

# Generate an HTML report
finops report --format html --input scan-results.json --output report.html

# Generate a CSV for spreadsheet analysis
finops report --format csv --input scan-results.json --output findings.csv
```

## Use a Custom Configuration

Create `finops.yaml` in your project directory:

```yaml
thresholds:
  snapshot_age_days: 60      # Flag snapshots older than 60 days
  idle_lb_days: 3            # Flag LBs idle for just 3 days

checks:
  nat_gateway: true
  unused_resources: true
  elasticache_scheduling: true
```

```bash
# --config goes before the subcommand. ./finops.yaml is also picked up without it.
finops --config finops.yaml scan --profile my-account
```

## Minimum IAM Permissions

The 4 checks call these read-only actions:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "cloudwatch:GetMetricStatistics",
                "ec2:DescribeAddresses",
                "ec2:DescribeImages",
                "ec2:DescribeInstances",
                "ec2:DescribeNatGateways",
                "ec2:DescribeSnapshots",
                "ec2:DescribeVolumes",
                "ec2:DescribeVpcs",
                "elasticache:DescribeCacheClusters",
                "elasticache:ListTagsForResource",
                "elasticloadbalancing:DescribeLoadBalancers",
                "s3:GetBucketLocation",
                "s3:GetLifecycleConfiguration",
                "s3:ListAllMyBuckets"
            ],
            "Resource": "*"
        }
    ]
}
```

The AWS managed policies `ViewOnlyAccess` and `CloudWatchReadOnlyAccess` are not enough: they leave out
`s3:GetBucketLocation`, `s3:GetLifecycleConfiguration` and `elasticache:ListTagsForResource`. Without those, the S3 and
ElastiCache checks skip the resource and print no error.
