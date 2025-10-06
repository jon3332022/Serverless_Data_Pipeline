# Serverless Data Pipeline - Quick Start Guide

## 🎯 Overview

This guide will help you deploy the production-ready serverless data pipeline in under 30 minutes.

**What you'll build:**
- Event-driven pipeline processing 500-5,000 events/sec
- 99.99% availability with multi-AZ deployment
- Complete observability with CloudWatch and X-Ray
- Cost-optimized infrastructure (~$3,127/month)

## 📋 Prerequisites

### Required Tools
```bash
# Check prerequisites
node --version  # v18.x or higher
python --version  # 3.11 or higher
aws --version  # AWS CLI v2
npm install -g aws-cdk@2.117.0
```

### AWS Account Setup
1. **IAM User** with permissions:
   - AdministratorAccess (or custom policy in docs/04-security-compliance.md)
2. **AWS Region:** us-east-1 (or configure in cdk.json)
3. **Budget Alert:** Set $5,000/month threshold in AWS Billing

### Environment Variables
```bash
export AWS_ACCOUNT_ID="123456789012"
export AWS_REGION="us-east-1"
export AWS_PROFILE="default"  # or your profile name
```

## 🚀 Deployment Steps

### Step 1: Clone and Install Dependencies (5 minutes)

```bash
# Clone repository
git clone https://github.com/your-org/serverless-data-pipeline.git
cd serverless-data-pipeline

# Install CDK dependencies
cd infrastructure/cdk
npm install

# Install Python dependencies (for Lambda)
cd ../../src/handlers/ingest
pip install -r requirements.txt

# Return to root
cd ../../..
```

### Step 2: Bootstrap AWS CDK (2 minutes)

```bash
cd infrastructure/cdk

# Bootstrap CDK (first time only)
cdk bootstrap aws://$AWS_ACCOUNT_ID/$AWS_REGION

# Expected output:
# ✅ Environment aws://123456789012/us-east-1 bootstrapped
```

### Step 3: Review Infrastructure (3 minutes)

```bash
# Synthesize CloudFormation template
cdk synth

# Review changes (what will be created)
cdk diff

# Expected resources:
# - DynamoDB tables (2)
# - EventBridge event bus
# - Lambda functions (1)
# - IAM roles (3)
# - CloudWatch log groups
# - SQS queues (DLQ)
```

### Step 4: Deploy to Dev Environment (10 minutes)

```bash
# Deploy all stacks
cdk deploy --all --context env=dev --require-approval never

# Monitor deployment progress
# This will create ~15 resources across 3 stacks:
# - DataPipelineDynamoDBStack-dev
# - DataPipelineStack-dev
# - DataPipelineMonitoringStack-dev

# Expected output:
# ✅ DataPipelineDynamoDBStack-dev
# ✅ DataPipelineStack-dev
# ✅ DataPipelineMonitoringStack-dev

# Outputs:
# TableName: data-pipeline-table
# EventBusName: data-pipeline-event-bus
# IngestFunctionArn: arn:aws:lambda:us-east-1:...
```

### Step 5: Verify Deployment (5 minutes)

```bash
# Check Lambda function
aws lambda list-functions --query 'Functions[?contains(FunctionName, `data-pipeline`)].FunctionName'

# Check DynamoDB tables
aws dynamodb list-tables --query 'TableNames[?contains(@, `data-pipeline`)]'

# Check EventBridge bus
aws events list-event-buses --query 'EventBuses[?contains(Name, `data-pipeline`)].Name'

# Expected output:
# ✅ Lambda: data-pipeline-ingest
# ✅ DynamoDB: data-pipeline-table, data-pipeline-idempotency
# ✅ EventBridge: data-pipeline-event-bus
```

### Step 6: Inject Test Events (5 minutes)

```bash
# Install Python dependencies for demo script
pip install boto3

# Inject 100 events over 10 seconds (10 events/sec)
python scripts/inject-events.py --rate 10 --duration 10

# Expected output:
# 🚀 Starting event injection...
#    Rate: 10 events/sec
#    Duration: 10 seconds
#    Total events: 100
# 
# ⏱️  Batch 1/10 | Progress: 10.0% | Sent: 10 | Failed: 0 | Rate: 10.0 events/sec
# ⏱️  Batch 2/10 | Progress: 20.0% | Sent: 20 | Failed: 0 | Rate: 10.0 events/sec
# ...
# ✅ Event injection completed!
#    Successful: 100
#    Failed: 0
#    Success rate: 100.00%
```

## 📊 View Results

### CloudWatch Logs
```bash
# View Lambda logs
aws logs tail /aws/lambda/data-pipeline-ingest --follow

# Query logs for errors
aws logs filter-log-events \
  --log-group-name /aws/lambda/data-pipeline-ingest \
  --filter-pattern "ERROR"
```

### DynamoDB Data
```bash
# Scan table (limit 10 items)
aws dynamodb scan \
  --table-name data-pipeline-table \
  --max-items 10

# Query by event type
aws dynamodb query \
  --table-name data-pipeline-table \
  --key-condition-expression "PK = :pk" \
  --expression-attribute-values '{":pk":{"S":"ORDER#order-12345"}}'
```

### CloudWatch Dashboard
```bash
# Open CloudWatch console
open "https://$AWS_REGION.console.aws.amazon.com/cloudwatch/home?region=$AWS_REGION#dashboards:name=DataPipelineDashboard"

# Or create URL
echo "https://$AWS_REGION.console.aws.amazon.com/cloudwatch/home?region=$AWS_REGION#dashboards:"
```

## 🧪 Run Load Test (Optional)

```bash
# Sustained load: 500 events/sec for 60 seconds
python scripts/inject-events.py --rate 500 --duration 60

# Peak load: 2,000 events/sec for 30 seconds
python scripts/inject-events.py --rate 2000 --duration 30

# Burst load: 5,000 events/sec for 10 seconds
python scripts/inject-events.py --rate 5000 --duration 10

# Monitor metrics in CloudWatch
# - Events processed
# - Processing latency (P95, P99)
# - Error rate
# - Lambda throttling
```

## 🔍 Troubleshooting

### Issue: Lambda throttling

**Symptom:** `Rate Exceeded` errors in CloudWatch Logs

**Solution:**
```bash
# Increase reserved concurrency
aws lambda put-function-concurrency \
  --function-name data-pipeline-ingest \
  --reserved-concurrent-executions 1000
```

### Issue: DynamoDB throttling

**Symptom:** `ProvisionedThroughputExceededException` in logs

**Solution:**
```bash
# Check current capacity
aws dynamodb describe-table \
  --table-name data-pipeline-table \
  --query 'Table.BillingModeSummary'

# Already on-demand mode (auto-scales)
# If on provisioned, increase WCU/RCU or switch to on-demand
```

### Issue: No events in DynamoDB

**Checklist:**
1. ✅ EventBridge rule enabled
2. ✅ Lambda has permissions to write to DynamoDB
3. ✅ No errors in Lambda logs
4. ✅ Event schema matches JSON schema

**Debug:**
```bash
# Check EventBridge rule status
aws events describe-rule \
  --event-bus-name data-pipeline-event-bus \
  --name route-to-ingest-lambda

# Check Lambda permissions
aws lambda get-policy --function-name data-pipeline-ingest

# Check recent Lambda invocations
aws lambda get-function \
  --function-name data-pipeline-ingest \
  --query 'Configuration.LastUpdateStatus'
```

## 🧹 Cleanup (Destroy Resources)

```bash
# WARNING: This will delete all data and resources

# Destroy all stacks
cd infrastructure/cdk
cdk destroy --all --context env=dev

# Confirm deletion when prompted
# This will delete:
# - Lambda functions
# - DynamoDB tables (and all data)
# - EventBridge bus
# - CloudWatch logs
# - IAM roles

# Verify cleanup
aws cloudformation list-stacks \
  --stack-status-filter DELETE_COMPLETE \
  --query 'StackSummaries[?contains(StackName, `DataPipeline`)].StackName'
```

## 📚 Next Steps

### Week 1: Foundation
- ✅ Deploy infrastructure (completed above)
- ⬜ Set up CI/CD pipeline (GitHub Actions)
- ⬜ Write unit tests
- ⬜ Configure CloudWatch alarms

### Week 2: Resilience & Observability
- ⬜ Test error handling and DLQ
- ⬜ Configure X-Ray tracing
- ⬜ Create CloudWatch dashboard
- ⬜ Set up PagerDuty integration

### Week 3: Performance & Testing
- ⬜ Run load tests (500, 2,000, 5,000 events/sec)
- ⬜ Optimize Lambda code
- ⬜ Configure provisioned concurrency
- ⬜ Write integration tests

### Week 4: Security & Production
- ⬜ Implement least-privilege IAM policies
- ⬜ Enable DynamoDB encryption with CMK
- ⬜ Configure CloudTrail auditing
- ⬜ Deploy to production

## 📖 Documentation

| Document | Purpose |
|----------|---------|
| [01-architecture.md](docs/01-architecture.md) | High-level architecture and diagrams |
| [02-component-design.md](docs/02-component-design.md) | Event schemas, Lambda patterns, DynamoDB design |
| [03-non-functional-requirements.md](docs/03-non-functional-requirements.md) | SLOs, availability, latency targets |
| [04-security-compliance.md](docs/04-security-compliance.md) | IAM policies, encryption, auditing |
| [05-observability-sre.md](docs/05-observability-sre.md) | Metrics, dashboards, runbooks |
| [06-testing-strategy.md](docs/06-testing-strategy.md) | Unit, integration, load testing |
| [07-cicd-deployment.md](docs/07-cicd-deployment.md) | CI/CD pipeline, canary deploys |
| [08-cost-capacity.md](docs/08-cost-capacity.md) | Cost estimation, optimization |
| [09-operational-runbook.md](docs/09-operational-runbook.md) | Demo scripts, incident procedures |
| [10-appendix.md](docs/10-appendix.md) | Trade-offs, alternatives, roadmap |

## 💡 Key Metrics to Monitor

| Metric | Target | Alert Threshold |
|--------|--------|-----------------|
| Availability | 99.99% | < 99.9% |
| Latency (P95) | < 150ms | > 200ms |
| Latency (P99) | < 300ms | > 500ms |
| Error Rate | < 0.1% | > 0.5% |
| DLQ Messages | 0 | > 10 messages |
| Lambda Throttling | 0 | > 0 throttles |

## 🆘 Support

- **Documentation:** [docs/](docs/)
- **Issues:** GitHub Issues
- **Architecture Questions:** `@data-platform-team` in Slack
- **Production Incidents:** PagerDuty (on-call rotation)

---

**Congratulations! 🎉** You've deployed a production-ready serverless data pipeline.

For detailed documentation, see [docs/01-architecture.md](docs/01-architecture.md).
