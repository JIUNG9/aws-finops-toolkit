# Example: Scan Multiple Accounts via AWS Organizations

## Architecture

```
Management Account (111111111111)
  |
  +-- finops-toolkit assumes FinOpsReadOnly role in each member account
  |
  +-- Dev Account (222222222222)
  +-- Staging Account (333333333333)
  +-- Production Account (444444444444)
```

## Prerequisites

1. AWS Organizations set up with a management account
2. A read-only IAM role deployed to all member accounts
3. Management account profile configured in AWS CLI, allowed to call `organizations:ListAccounts` and `sts:AssumeRole`
4. The toolkit installed from source, as in [single-account.md](single-account.md#setup)

## Step 1: Create the IAM Role in Member Accounts

Deploy this IAM role to each member account (via CloudFormation StackSets or Terraform). `--org` scans the management
account too, so create the role there as well; service-managed StackSets do not deploy to it.

```json
{
    "AWSTemplateFormatVersion": "2010-09-09",
    "Description": "FinOps read-only role for aws-finops-toolkit",
    "Parameters": {
        "ManagementAccountId": {
            "Type": "String",
            "Description": "AWS Account ID of the management account"
        }
    },
    "Resources": {
        "FinOpsReadOnlyRole": {
            "Type": "AWS::IAM::Role",
            "Properties": {
                "RoleName": "FinOpsReadOnly",
                "AssumeRolePolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {
                                "AWS": { "Fn::Sub": "arn:aws:iam::${ManagementAccountId}:root" }
                            },
                            "Action": "sts:AssumeRole"
                        }
                    ]
                },
                "Policies": [
                    {
                        "PolicyName": "FinOpsToolkitRead",
                        "PolicyDocument": {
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
                    }
                ]
            }
        }
    }
}
```

## Step 2: Configure the Management Account Profile

```ini
# ~/.aws/config

[profile mgmt]
region = us-east-1
# Management account credentials (SSO, IAM user, or instance role)
```

## Step 3: Scan via Organizations

```bash
# Scan all active accounts
finops scan --org --management-profile mgmt --role-name FinOpsReadOnly

# Scan with specific checks only
finops scan --org --management-profile mgmt --role-name FinOpsReadOnly --checks elasticache_scheduling,unused_resources

# Save results and generate a report
finops scan --org --management-profile mgmt --role-name FinOpsReadOnly --output org-scan.json
finops report --format html --input org-scan.json --output org-report.html
```

## Alternative: Profile-Based Multi-Account

If you don't use Organizations, configure profiles for each account and list them:

```ini
# ~/.aws/config

[profile dev]
region = us-east-1
role_arn = arn:aws:iam::222222222222:role/FinOpsReadOnly
source_profile = mgmt

[profile staging]
region = us-east-1
role_arn = arn:aws:iam::333333333333:role/FinOpsReadOnly
source_profile = mgmt

[profile production]
region = us-east-1
role_arn = arn:aws:iam::444444444444:role/FinOpsReadOnly
source_profile = mgmt
```

```bash
# Scan all profiles
finops scan --profiles dev,staging,production
```

Or configure them in `finops.yaml`:

```yaml
accounts:
  - profile: dev
  - profile: staging
  - profile: production

checks:
  nat_gateway: true
  unused_resources: true
  elasticache_scheduling: true
```

```bash
# --config goes before the subcommand. ./finops.yaml is also picked up without it.
finops --config finops.yaml scan
```

## Output

The scan prints one panel per account, then a table of findings (or "No optimization opportunities found."), then a
summary with total findings, monthly savings and annual savings. With `--profiles`, the name in brackets is the profile
name; with `--org`, it is the account name from Organizations.
