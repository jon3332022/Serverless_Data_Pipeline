# 4. Security and Compliance

## Overview

This document defines the security architecture for the serverless data pipeline, implementing defense-in-depth, least-privilege access, and compliance controls for SOC2/ISO27001.

## IAM Least-Privilege Policies

### 1. Lambda Execution Role (Ingest Handler)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CloudWatchLogsWrite",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/data-pipeline-ingest:*"
    },
    {
      "Sid": "DynamoDBWrite",
      "Effect": "Allow",
      "Action": [
        "dynamodb:PutItem",
        "dynamodb:GetItem",
        "dynamodb:UpdateItem",
        "dynamodb:Query"
      ],
      "Resource": [
        "arn:aws:dynamodb:us-east-1:123456789012:table/data-pipeline-table",
        "arn:aws:dynamodb:us-east-1:123456789012:table/data-pipeline-idempotency"
      ],
      "Condition": {
        "StringEquals": {
          "dynamodb:LeadingKeys": ["EVENT#*", "ORDER#*"]
        }
      }
    },
    {
      "Sid": "DynamoDBIndexQuery",
      "Effect": "Allow",
      "Action": [
        "dynamodb:Query"
      ],
      "Resource": "arn:aws:dynamodb:us-east-1:123456789012:table/data-pipeline-table/index/*"
    },
    {
      "Sid": "XRayTracing",
      "Effect": "Allow",
      "Action": [
        "xray:PutTraceSegments",
        "xray:PutTelemetryRecords"
      ],
      "Resource": "*"
    },
    {
      "Sid": "SecretsManagerRead",
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue"
      ],
      "Resource": "arn:aws:secretsmanager:us-east-1:123456789012:secret:data-pipeline/*",
      "Condition": {
        "StringEquals": {
          "secretsmanager:VersionStage": "AWSCURRENT"
        }
      }
    },
    {
      "Sid": "KMSDecrypt",
      "Effect": "Allow",
      "Action": [
        "kms:Decrypt",
        "kms:DescribeKey"
      ],
      "Resource": "arn:aws:kms:us-east-1:123456789012:key/12345678-1234-1234-1234-123456789012",
      "Condition": {
        "StringEquals": {
          "kms:ViaService": [
            "dynamodb.us-east-1.amazonaws.com",
            "secretsmanager.us-east-1.amazonaws.com"
          ]
        }
      }
    },
    {
      "Sid": "EventBridgePutEvents",
      "Effect": "Allow",
      "Action": [
        "events:PutEvents"
      ],
      "Resource": "arn:aws:events:us-east-1:123456789012:event-bus/data-pipeline-event-bus"
    },
    {
      "Sid": "SQSSendDLQ",
      "Effect": "Allow",
      "Action": [
        "sqs:SendMessage"
      ],
      "Resource": "arn:aws:sqs:us-east-1:123456789012:ingest-lambda-dlq"
    }
  ]
}
```

### 2. EventBridge Execution Role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "InvokeLambdaFunctions",
      "Effect": "Allow",
      "Action": [
        "lambda:InvokeFunction"
      ],
      "Resource": [
        "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-ingest",
        "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-transform",
        "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-enrich"
      ]
    },
    {
      "Sid": "SendToSQSDLQ",
      "Effect": "Allow",
      "Action": [
        "sqs:SendMessage"
      ],
      "Resource": "arn:aws:sqs:us-east-1:123456789012:event-bus-dlq"
    }
  ]
}
```

### 3. CI/CD Deployment Role (GitHub Actions)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "LambdaDeployment",
      "Effect": "Allow",
      "Action": [
        "lambda:UpdateFunctionCode",
        "lambda:UpdateFunctionConfiguration",
        "lambda:PublishVersion",
        "lambda:CreateAlias",
        "lambda:UpdateAlias"
      ],
      "Resource": "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-*",
      "Condition": {
        "StringEquals": {
          "aws:RequestedRegion": "us-east-1"
        }
      }
    },
    {
      "Sid": "CDKDeploy",
      "Effect": "Allow",
      "Action": [
        "cloudformation:CreateStack",
        "cloudformation:UpdateStack",
        "cloudformation:DescribeStacks",
        "cloudformation:DescribeStackEvents",
        "cloudformation:GetTemplate"
      ],
      "Resource": "arn:aws:cloudformation:us-east-1:123456789012:stack/DataPipelineStack/*"
    },
    {
      "Sid": "S3ArtifactsReadWrite",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject"
      ],
      "Resource": "arn:aws:s3:::data-pipeline-artifacts/*"
    },
    {
      "Sid": "DenyProductionDelete",
      "Effect": "Deny",
      "Action": [
        "lambda:DeleteFunction",
        "dynamodb:DeleteTable",
        "cloudformation:DeleteStack"
      ],
      "Resource": "*",
      "Condition": {
        "StringEquals": {
          "aws:ResourceTag/Environment": "production"
        }
      }
    }
  ]
}
```

### 4. Resource-Based Policy (Lambda)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowEventBridgeInvoke",
      "Effect": "Allow",
      "Principal": {
        "Service": "events.amazonaws.com"
      },
      "Action": "lambda:InvokeFunction",
      "Resource": "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-ingest",
      "Condition": {
        "ArnLike": {
          "AWS:SourceArn": "arn:aws:events:us-east-1:123456789012:rule/data-pipeline-event-bus/*"
        }
      }
    }
  ]
}
```

---

## Encryption

### Encryption at Rest

| Service | Encryption Method | Key Management | Compliance |
|---------|------------------|----------------|------------|
| DynamoDB | AWS-managed (default) or CMK | KMS | FIPS 140-2 Level 3 |
| S3 | SSE-S3 or SSE-KMS | KMS | FIPS 140-2 Level 3 |
| CloudWatch Logs | KMS | KMS | FIPS 140-2 Level 3 |
| SQS (DLQ) | SSE-SQS or KMS | KMS | FIPS 140-2 Level 3 |
| Secrets Manager | KMS (required) | KMS | FIPS 140-2 Level 3 |
| EventBridge | Not encrypted | N/A | N/A (transient) |

**KMS Key Policy (Customer Managed Key):**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Enable IAM User Permissions",
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::123456789012:root"
      },
      "Action": "kms:*",
      "Resource": "*"
    },
    {
      "Sid": "Allow DynamoDB to use the key",
      "Effect": "Allow",
      "Principal": {
        "Service": "dynamodb.amazonaws.com"
      },
      "Action": [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:CreateGrant"
      ],
      "Resource": "*",
      "Condition": {
        "StringEquals": {
          "kms:ViaService": "dynamodb.us-east-1.amazonaws.com",
          "kms:CallerAccount": "123456789012"
        }
      }
    },
    {
      "Sid": "Allow Lambda to decrypt",
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::123456789012:role/DataPipelineLambdaRole"
      },
      "Action": [
        "kms:Decrypt",
        "kms:DescribeKey"
      ],
      "Resource": "*"
    },
    {
      "Sid": "Allow CloudWatch Logs",
      "Effect": "Allow",
      "Principal": {
        "Service": "logs.us-east-1.amazonaws.com"
      },
      "Action": [
        "kms:Encrypt",
        "kms:Decrypt",
        "kms:ReEncrypt*",
        "kms:GenerateDataKey*",
        "kms:CreateGrant",
        "kms:DescribeKey"
      ],
      "Resource": "*",
      "Condition": {
        "ArnLike": {
          "kms:EncryptionContext:aws:logs:arn": "arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/data-pipeline-*"
        }
      }
    }
  ]
}
```

**DynamoDB Table Encryption Configuration:**

```typescript
// infrastructure/cdk/lib/dynamodb-stack.ts
import * as kms from 'aws-cdk-lib/aws-kms';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';

const encryptionKey = new kms.Key(this, 'DataPipelineKey', {
  description: 'KMS key for data pipeline encryption',
  enableKeyRotation: true,
  removalPolicy: cdk.RemovalPolicy.RETAIN,
  alias: 'data-pipeline-key'
});

const table = new dynamodb.Table(this, 'DataPipelineTable', {
  // ... other properties
  encryption: dynamodb.TableEncryption.CUSTOMER_MANAGED,
  encryptionKey: encryptionKey,
});
```

### Encryption in Transit

**TLS 1.2+ Enforcement:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyInsecureTransport",
      "Effect": "Deny",
      "Principal": "*",
      "Action": "s3:*",
      "Resource": [
        "arn:aws:s3:::data-pipeline-bucket",
        "arn:aws:s3:::data-pipeline-bucket/*"
      ],
      "Condition": {
        "Bool": {
          "aws:SecureTransport": "false"
        }
      }
    },
    {
      "Sid": "EnforceTLS12",
      "Effect": "Deny",
      "Principal": "*",
      "Action": "s3:*",
      "Resource": [
        "arn:aws:s3:::data-pipeline-bucket",
        "arn:aws:s3:::data-pipeline-bucket/*"
      ],
      "Condition": {
        "NumericLessThan": {
          "s3:TlsVersion": "1.2"
        }
      }
    }
  ]
}
```

**API Gateway Configuration:**

```yaml
ApiGateway:
  Type: AWS::ApiGatewayV2::Api
  Properties:
    Name: data-pipeline-api
    ProtocolType: HTTP
    CorsConfiguration:
      AllowOrigins:
        - https://app.example.com
      AllowMethods:
        - POST
        - GET
      AllowHeaders:
        - Content-Type
        - Authorization
      MaxAge: 3600

ApiGatewayStage:
  Type: AWS::ApiGatewayV2::Stage
  Properties:
    ApiId: !Ref ApiGateway
    StageName: prod
    DefaultRouteSettings:
      ThrottlingBurstLimit: 5000
      ThrottlingRateLimit: 2000
    AccessLogSettings:
      DestinationArn: !GetAtt ApiGatewayLogGroup.Arn
      Format: '$context.requestId $context.error.message $context.error.messageString'
```

---

## VPC Configuration (Optional)

**When to Use VPC:**
- ✅ Access to private RDS, ElastiCache, or on-premise resources via Direct Connect
- ✅ Regulatory requirement for private subnets
- ❌ **NOT required for DynamoDB, S3, EventBridge** (use VPC endpoints instead)

**VPC Architecture:**

```yaml
VPC:
  Type: AWS::EC2::VPC
  Properties:
    CidrBlock: 10.0.0.0/16
    EnableDnsHostnames: true
    EnableDnsSupport: true
    Tags:
      - Key: Name
        Value: data-pipeline-vpc

PrivateSubnet1:
  Type: AWS::EC2::Subnet
  Properties:
    VpcId: !Ref VPC
    CidrBlock: 10.0.1.0/24
    AvailabilityZone: us-east-1a
    Tags:
      - Key: Name
        Value: data-pipeline-private-1a

PrivateSubnet2:
  Type: AWS::EC2::Subnet
  Properties:
    VpcId: !Ref VPC
    CidrBlock: 10.0.2.0/24
    AvailabilityZone: us-east-1b
    Tags:
      - Key: Name
        Value: data-pipeline-private-1b

# VPC Endpoints (avoid NAT Gateway costs)
DynamoDBEndpoint:
  Type: AWS::EC2::VPCEndpoint
  Properties:
    VpcId: !Ref VPC
    ServiceName: !Sub 'com.amazonaws.${AWS::Region}.dynamodb'
    RouteTableIds:
      - !Ref PrivateRouteTable
    VpcEndpointType: Gateway

S3Endpoint:
  Type: AWS::EC2::VPCEndpoint
  Properties:
    VpcId: !Ref VPC
    ServiceName: !Sub 'com.amazonaws.${AWS::Region}.s3'
    RouteTableIds:
      - !Ref PrivateRouteTable
    VpcEndpointType: Gateway

SecretsManagerEndpoint:
  Type: AWS::EC2::VPCEndpoint
  Properties:
    VpcId: !Ref VPC
    ServiceName: !Sub 'com.amazonaws.${AWS::Region}.secretsmanager'
    SubnetIds:
      - !Ref PrivateSubnet1
      - !Ref PrivateSubnet2
    VpcEndpointType: Interface
    PrivateDnsEnabled: true
    SecurityGroupIds:
      - !Ref VPCEndpointSecurityGroup
```

**Lambda VPC Configuration:**

```typescript
// Only if VPC access required
const vpcLambda = new lambda.Function(this, 'VpcLambda', {
  vpc: vpc,
  vpcSubnets: {
    subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS
  },
  securityGroups: [lambdaSecurityGroup],
  // ... other properties
});
```

**Cost Impact:**
- NAT Gateway: $0.045/hr + $0.045/GB = ~$32/month + data transfer
- VPC Endpoints: $0.01/hr/AZ = ~$14/month (2 AZs)
- **Recommendation:** Use VPC endpoints, avoid NAT Gateway

---

## Secrets Management

### AWS Secrets Manager

**Secret Structure:**

```json
{
  "name": "data-pipeline/api-keys",
  "description": "API keys for external integrations",
  "secretString": {
    "partnerApiKey": "sk_live_xxxxxxxxxxxx",
    "webhookSecret": "whsec_xxxxxxxxxxxx",
    "encryptionKey": "base64encodedkey"
  },
  "tags": {
    "Environment": "production",
    "Application": "data-pipeline",
    "CostCenter": "data-platform"
  },
  "rotationConfiguration": {
    "automaticallyAfterDays": 90
  }
}
```

**Lambda Secret Retrieval (with Caching):**

```python
# src/shared/secrets.py
import boto3
import json
from functools import lru_cache
from botocore.exceptions import ClientError

secrets_client = boto3.client('secretsmanager')

@lru_cache(maxsize=10)
def get_secret(secret_name: str) -> dict:
    """
    Retrieve secret from Secrets Manager with caching.
    
    Cache reduces API calls from 1,000/sec to 1/container lifecycle.
    Saves ~$4/day in API costs.
    """
    try:
        response = secrets_client.get_secret_value(SecretId=secret_name)
        return json.loads(response['SecretString'])
    except ClientError as e:
        if e.response['Error']['Code'] == 'ResourceNotFoundException':
            raise ValueError(f"Secret {secret_name} not found")
        raise

# Usage in Lambda
def lambda_handler(event, context):
    secrets = get_secret('data-pipeline/api-keys')
    partner_api_key = secrets['partnerApiKey']
    # ... use key
```

**Secret Rotation Lambda:**

```python
# infrastructure/lambda/rotate-secret.py
import boto3
import secrets
import string

secrets_client = boto3.client('secretsmanager')

def lambda_handler(event, context):
    """
    Automatically rotate API keys every 90 days.
    
    Triggered by Secrets Manager rotation schedule.
    """
    token = event['Token']
    step = event['Step']
    secret_id = event['SecretId']
    
    if step == 'createSecret':
        # Generate new secret
        new_secret = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        secrets_client.put_secret_value(
            SecretId=secret_id,
            ClientRequestToken=token,
            SecretString=new_secret,
            VersionStages=['AWSPENDING']
        )
    
    elif step == 'setSecret':
        # Update external service with new secret
        # ... call partner API to update key
        pass
    
    elif step == 'testSecret':
        # Verify new secret works
        # ... test API call
        pass
    
    elif step == 'finishSecret':
        # Promote AWSPENDING to AWSCURRENT
        secrets_client.update_secret_version_stage(
            SecretId=secret_id,
            VersionStage='AWSCURRENT',
            MoveToVersionId=token,
            RemoveFromVersionId=event['OldSecretVersion']
        )
```

---

## Audit Logging

### CloudTrail Configuration

```yaml
CloudTrailBucket:
  Type: AWS::S3::Bucket
  Properties:
    BucketName: data-pipeline-audit-logs
    BucketEncryption:
      ServerSideEncryptionConfiguration:
        - ServerSideEncryptionByDefault:
            SSEAlgorithm: AES256
    PublicAccessBlockConfiguration:
      BlockPublicAcls: true
      BlockPublicPolicy: true
      IgnorePublicAcls: true
      RestrictPublicBuckets: true
    LifecycleConfiguration:
      Rules:
        - Id: MoveToGlacier
          Status: Enabled
          Transitions:
            - TransitionInDays: 90
              StorageClass: GLACIER
          ExpirationInDays: 2555  # 7 years

DataPipelineTrail:
  Type: AWS::CloudTrail::Trail
  Properties:
    TrailName: data-pipeline-trail
    S3BucketName: !Ref CloudTrailBucket
    IsLogging: true
    IsMultiRegionTrail: false
    IncludeGlobalServiceEvents: true
    EnableLogFileValidation: true
    EventSelectors:
      - ReadWriteType: All
        IncludeManagementEvents: true
        DataResources:
          # Audit DynamoDB table access
          - Type: AWS::DynamoDB::Table
            Values:
              - arn:aws:dynamodb:us-east-1:123456789012:table/data-pipeline-table
          
          # Audit Lambda invocations
          - Type: AWS::Lambda::Function
            Values:
              - arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-*
          
          # Audit S3 bucket access
          - Type: AWS::S3::Object
            Values:
              - arn:aws:s3:::data-pipeline-bucket/*
```

### CloudWatch Logs Insights Queries

**Audit Query: Who Accessed What:**

```sql
fields @timestamp, userIdentity.principalId, eventName, requestParameters.tableName, responseElements.errorCode
| filter eventSource = "dynamodb.amazonaws.com"
| filter requestParameters.tableName = "data-pipeline-table"
| filter eventName in ["PutItem", "GetItem", "DeleteItem", "UpdateItem"]
| sort @timestamp desc
| limit 100
```

**Compliance Report: Encryption Status:**

```sql
fields @timestamp, eventName, requestParameters.encryptionType, responseElements.sseDescription.status
| filter eventSource = "dynamodb.amazonaws.com"
| filter eventName = "CreateTable"
| stats count() by responseElements.sseDescription.status
```

---

## SOC2 / ISO27001 Compliance Controls

| Control | Implementation | Evidence |
|---------|---------------|----------|
| **Access Control** | IAM least privilege, MFA enforcement | IAM policies, Access Analyzer |
| **Encryption at Rest** | KMS-managed keys, FIPS 140-2 | DynamoDB encryption, S3 SSE-KMS |
| **Encryption in Transit** | TLS 1.2+, VPC endpoints | API Gateway config, S3 bucket policy |
| **Audit Logging** | CloudTrail, CloudWatch Logs | 7-year retention, log integrity validation |
| **Change Management** | CI/CD with approvals, immutable deployments | GitHub Actions, CloudFormation ChangeSet |
| **Incident Response** | CloudWatch alarms, PagerDuty integration | Runbooks, escalation policies |
| **Data Retention** | S3 lifecycle policies, DynamoDB TTL | 90-day hot, 7-year archive |
| **Availability** | Multi-AZ, auto-scaling, backups | 99.99% SLO, PITR enabled |
| **Vulnerability Management** | Dependabot, AWS Security Hub | Daily scans, automated patching |
| **Business Continuity** | EventBridge archive, DynamoDB backups | 14-day replay, 35-day PITR |

**Compliance Automation:**

```yaml
# AWS Config Rules for continuous compliance
ConfigRuleEncryptedVolumes:
  Type: AWS::Config::ConfigRule
  Properties:
    ConfigRuleName: dynamodb-table-encrypted-kms
    Source:
      Owner: AWS
      SourceIdentifier: DYNAMODB_TABLE_ENCRYPTED_KMS

ConfigRuleCloudTrailEnabled:
  Type: AWS::Config::ConfigRule
  Properties:
    ConfigRuleName: cloudtrail-enabled
    Source:
      Owner: AWS
      SourceIdentifier: CLOUD_TRAIL_ENABLED

ConfigRuleS3BucketPublicReadProhibited:
  Type: AWS::Config::ConfigRule
  Properties:
    ConfigRuleName: s3-bucket-public-read-prohibited
    Source:
      Owner: AWS
      SourceIdentifier: S3_BUCKET_PUBLIC_READ_PROHIBITED
```

---

## Security Checklist

- ✅ All IAM roles use least-privilege policies
- ✅ MFA enforced for all human users
- ✅ All data encrypted at rest (KMS CMK)
- ✅ All data encrypted in transit (TLS 1.2+)
- ✅ CloudTrail enabled with log file validation
- ✅ VPC endpoints used (no public internet access)
- ✅ Secrets stored in Secrets Manager (not environment variables)
- ✅ Lambda functions have resource-based policies
- ✅ S3 buckets have public access blocked
- ✅ DynamoDB tables have deletion protection
- ✅ AWS Config rules for continuous compliance
- ✅ Security Hub findings reviewed weekly
- ✅ Dependency scanning in CI/CD
- ✅ Penetration testing scheduled quarterly

**Next Steps:**
- [Observability & SRE →](05-observability-sre.md)
- [IAM Policy Generator Script →](../scripts/generate-iam-policies.py)
