# 2. Detailed Component Design

## Event Producers and Contract

### Event Schema (JSON Schema)

**Event Contract: Data Ingestion Event v1.0**

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "https://data-pipeline.example.com/schemas/data-ingestion-v1.json",
  "title": "DataIngestionEvent",
  "version": "1.0.0",
  "description": "Schema for data ingestion events in the serverless pipeline",
  "type": "object",
  "required": ["version", "id", "timestamp", "source", "eventType", "data"],
  "properties": {
    "version": {
      "type": "string",
      "const": "1.0",
      "description": "Schema version for backward compatibility"
    },
    "id": {
      "type": "string",
      "format": "uuid",
      "description": "Unique event identifier (UUID v7 with timestamp)"
    },
    "timestamp": {
      "type": "string",
      "format": "date-time",
      "description": "ISO 8601 timestamp (UTC) when event was generated"
    },
    "source": {
      "type": "string",
      "enum": ["api-gateway", "iot-core", "s3-upload", "batch-import", "partner-webhook"],
      "description": "Event source system"
    },
    "eventType": {
      "type": "string",
      "enum": ["data.created", "data.updated", "data.deleted", "data.imported"],
      "description": "Event type following CloudEvents spec"
    },
    "correlationId": {
      "type": "string",
      "format": "uuid",
      "description": "Correlation ID for distributed tracing"
    },
    "metadata": {
      "type": "object",
      "properties": {
        "sourceIp": {"type": "string", "format": "ipv4"},
        "userId": {"type": "string"},
        "apiVersion": {"type": "string"},
        "region": {"type": "string"}
      },
      "additionalProperties": true
    },
    "data": {
      "type": "object",
      "required": ["entityId", "entityType"],
      "properties": {
        "entityId": {"type": "string"},
        "entityType": {"type": "string"},
        "payload": {
          "type": "object",
          "description": "Application-specific payload (max 256 KB)"
        }
      },
      "additionalProperties": false
    }
  },
  "additionalProperties": false
}
```

**Example Event Payload:**

```json
{
  "version": "1.0",
  "id": "018c3f5e-7b2a-7890-a1b2-3c4d5e6f7890",
  "timestamp": "2025-10-05T14:32:15.123Z",
  "source": "api-gateway",
  "eventType": "data.created",
  "correlationId": "018c3f5e-7b2a-7890-a1b2-3c4d5e6f7891",
  "metadata": {
    "sourceIp": "203.0.113.42",
    "userId": "user-12345",
    "apiVersion": "v2",
    "region": "us-east-1"
  },
  "data": {
    "entityId": "order-98765",
    "entityType": "order",
    "payload": {
      "customerId": "cust-54321",
      "amount": 149.99,
      "currency": "USD",
      "items": [
        {"sku": "PROD-001", "quantity": 2, "price": 74.995}
      ]
    }
  }
}
```

### Schema Versioning Strategy

| Version | Change Type | Migration Strategy | Deprecation Timeline |
|---------|-------------|-------------------|----------------------|
| 1.0 → 1.1 | Add optional field `metadata.tenantId` | Dual-write (6 months) | Handlers support both |
| 1.1 → 2.0 | Change `data.payload` to `data.attributes` | Parallel deployment | 1.x deprecated after 12 months |

**EventBridge Schema Registry Configuration:**

```json
{
  "RegistryName": "DataPipelineSchemaRegistry",
  "Schemas": [
    {
      "SchemaName": "data.ingestion@DataIngestionEvent",
      "Type": "JSONSchemaDraft4",
      "Description": "Data ingestion event schema",
      "Content": "{ /* JSON Schema above */ }",
      "Tags": {
        "Version": "1.0.0",
        "Owner": "data-platform-team",
        "Compliance": "SOC2"
      }
    }
  ]
}
```

---

## Event Routing (Amazon EventBridge)

### EventBridge Custom Bus Configuration

```json
{
  "Name": "data-pipeline-event-bus",
  "Description": "Custom event bus for data pipeline events",
  "Tags": [
    {"Key": "Environment", "Value": "production"},
    {"Key": "CostCenter", "Value": "data-platform"}
  ],
  "DeadLetterConfig": {
    "Arn": "arn:aws:sqs:us-east-1:123456789012:event-bus-dlq"
  },
  "Archive": {
    "Name": "data-pipeline-archive",
    "RetentionDays": 14,
    "Description": "14-day archive for disaster recovery"
  }
}
```

### EventBridge Rules

#### Rule 1: Ingest All Data Events

```json
{
  "Name": "route-to-ingest-lambda",
  "Description": "Route all data.* events to ingestion Lambda",
  "EventBusName": "data-pipeline-event-bus",
  "EventPattern": {
    "source": ["api-gateway", "iot-core", "s3-upload"],
    "detail-type": ["data.created", "data.updated", "data.deleted"],
    "detail": {
      "version": ["1.0"]
    }
  },
  "State": "ENABLED",
  "Targets": [
    {
      "Id": "ingest-lambda-target",
      "Arn": "arn:aws:lambda:us-east-1:123456789012:function:data-pipeline-ingest",
      "RetryPolicy": {
        "MaximumRetryAttempts": 3,
        "MaximumEventAge": 3600
      },
      "DeadLetterConfig": {
        "Arn": "arn:aws:sqs:us-east-1:123456789012:ingest-lambda-dlq"
      }
    }
  ]
}
```

#### Rule 2: Route High-Priority Events

```json
{
  "Name": "route-high-priority-events",
  "EventPattern": {
    "source": ["api-gateway"],
    "detail-type": ["data.created"],
    "detail": {
      "metadata": {
        "priority": ["high", "critical"]
      }
    }
  },
  "Targets": [
    {
      "Id": "priority-processing-lambda",
      "Arn": "arn:aws:lambda:us-east-1:123456789012:function:priority-processor"
    },
    {
      "Id": "sns-notification",
      "Arn": "arn:aws:sns:us-east-1:123456789012:high-priority-alerts"
    }
  ]
}
```

#### Rule 3: Archive and Analytics

```json
{
  "Name": "archive-to-s3-kinesis",
  "EventPattern": {
    "source": [{"prefix": ""}],
    "detail-type": [{"prefix": "data."}]
  },
  "Targets": [
    {
      "Id": "kinesis-firehose-target",
      "Arn": "arn:aws:firehose:us-east-1:123456789012:deliverystream/data-pipeline-archive",
      "RoleArn": "arn:aws:iam::123456789012:role/EventBridgeToKinesisRole"
    }
  ]
}
```

### Dead Letter Queue (DLQ) Design

**SQS DLQ Configuration:**

```yaml
DLQs:
  IngestLambdaDLQ:
    Type: AWS::SQS::Queue
    Properties:
      QueueName: data-pipeline-ingest-dlq
      MessageRetentionPeriod: 1209600  # 14 days
      VisibilityTimeout: 300
      KmsMasterKeyId: alias/aws/sqs
      RedriveAllowPolicy:
        redrivePermission: allowAll
      Tags:
        - Key: Purpose
          Value: Dead letter queue for failed ingestion events

  EventBusDLQ:
    Type: AWS::SQS::Queue
    Properties:
      QueueName: event-bus-dlq
      MessageRetentionPeriod: 1209600
```

**DLQ Monitoring Alarm:**

```yaml
DLQAlarm:
  Type: AWS::CloudWatch::Alarm
  Properties:
    AlarmName: data-pipeline-dlq-messages
    MetricName: ApproximateNumberOfMessagesVisible
    Namespace: AWS/SQS
    Statistic: Sum
    Period: 300
    EvaluationPeriods: 1
    Threshold: 10
    ComparisonOperator: GreaterThanThreshold
    AlarmActions:
      - arn:aws:sns:us-east-1:123456789012:on-call-alerts
```

---

## Lambda Design Patterns

### 1. Idempotency Pattern

**Implementation using AWS Lambda Powertools:**

```python
# src/handlers/ingest/idempotency.py
import boto3
import hashlib
from datetime import datetime, timedelta
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    idempotent
)

# Idempotency table configuration
dynamodb = boto3.resource('dynamodb')
persistence_layer = DynamoDBPersistenceLayer(
    table_name='data-pipeline-idempotency',
    key_attr='idempotency_key',
    expiry_attr='expiration',
    status_attr='status',
    data_attr='data',
    validation_key_attr='validation'
)

# Configure TTL (24 hours)
persistence_layer.configure(
    event_key_jmespath='id',  # Use event.id as idempotency key
    expires_after_seconds=86400
)

@idempotent(persistence_store=persistence_layer)
def process_event(event: dict) -> dict:
    """
    Idempotent event processing.
    
    If event.id already processed within 24h, returns cached result.
    Otherwise processes event and caches result.
    """
    # Processing logic here
    return {"status": "processed", "timestamp": datetime.utcnow().isoformat()}
```

**DynamoDB Idempotency Table Schema:**

```yaml
IdempotencyTable:
  Type: AWS::DynamoDB::Table
  Properties:
    TableName: data-pipeline-idempotency
    BillingMode: PAY_PER_REQUEST
    AttributeDefinitions:
      - AttributeName: idempotency_key
        AttributeType: S
    KeySchema:
      - AttributeName: idempotency_key
        KeyType: HASH
    TimeToLiveSpecification:
      Enabled: true
      AttributeName: expiration
    StreamSpecification:
      StreamViewType: NEW_AND_OLD_IMAGES
    PointInTimeRecoverySpecification:
      PointInTimeRecoveryEnabled: true
```

### 2. Cold Start Mitigation

**Strategy: Provisioned Concurrency + Lazy Initialization**

```python
# src/handlers/ingest/handler.py
import os
import boto3
from functools import lru_cache

# Global scope (initialized once per container)
dynamodb = None
logger = None

@lru_cache(maxsize=1)
def get_dynamodb_table():
    """Lazy initialization with caching."""
    global dynamodb
    if dynamodb is None:
        dynamodb = boto3.resource('dynamodb')
    return dynamodb.Table(os.environ['TABLE_NAME'])

@lru_cache(maxsize=1)
def get_logger():
    """Initialize structured logger once."""
    from aws_lambda_powertools import Logger
    return Logger(service="data-pipeline-ingest")

def lambda_handler(event, context):
    """
    Main handler with lazy initialization.
    
    Cold start: ~800ms (with provisioned concurrency: ~50ms)
    Warm start: ~20ms
    """
    table = get_dynamodb_table()
    logger = get_logger()
    
    # Processing logic
    logger.info("Processing event", extra={"event_id": event['id']})
    # ...
```

**CDK Configuration for Provisioned Concurrency:**

```typescript
// infrastructure/cdk/lib/event-pipeline-stack.ts
const ingestFunction = new lambda.Function(this, 'IngestFunction', {
  runtime: lambda.Runtime.PYTHON_3_11,
  handler: 'handler.lambda_handler',
  code: lambda.Code.fromAsset('../../src/handlers/ingest'),
  memorySize: 512,
  timeout: cdk.Duration.seconds(30),
  reservedConcurrentExecutions: 500,
  environment: {
    TABLE_NAME: dataTable.tableName,
    POWERTOOLS_SERVICE_NAME: 'data-pipeline-ingest',
    LOG_LEVEL: 'INFO'
  }
});

// Provisioned concurrency for baseline traffic
const alias = ingestFunction.addAlias('live', {
  provisionedConcurrentExecutions: 100,
  description: 'Production alias with provisioned concurrency'
});
```

### 3. Concurrency Control

**Reserved vs. Provisioned Concurrency Strategy:**

| Traffic Pattern | Reserved | Provisioned | Burst |
|----------------|----------|-------------|-------|
| Baseline (500 events/sec) | 500 | 100 | 0 |
| Peak (2,000 events/sec) | 500 | 100 | 400 |
| Spike (5,000 events/sec) | 500 | 100 | 1,000 |

**Auto-scaling Configuration:**

```yaml
ProvisionedConcurrencyAutoScaling:
  Type: AWS::ApplicationAutoScaling::ScalableTarget
  Properties:
    ServiceNamespace: lambda
    ResourceId: function:data-pipeline-ingest:live
    ScalableDimension: lambda:function:ProvisionedConcurrentExecutions
    MinCapacity: 100
    MaxCapacity: 500

ScalingPolicy:
  Type: AWS::ApplicationAutoScaling::ScalingPolicy
  Properties:
    PolicyName: LambdaProvisionedConcurrencyScaling
    PolicyType: TargetTrackingScaling
    ScalingTargetId: !Ref ProvisionedConcurrencyAutoScaling
    TargetTrackingScalingPolicyConfiguration:
      TargetValue: 0.70  # 70% utilization
      PredefinedMetricSpecification:
        PredefinedMetricType: LambdaProvisionedConcurrencyUtilization
```

### 4. Error Handling and Retries

**Lambda Retry Configuration:**

```python
# src/handlers/ingest/handler.py
from aws_lambda_powertools import Logger, Tracer
from aws_lambda_powertools.utilities.typing import LambdaContext
import boto3
from botocore.exceptions import ClientError

logger = Logger()
tracer = Tracer()

class RetryableException(Exception):
    """Retriable errors (Lambda will retry)."""
    pass

class NonRetryableException(Exception):
    """Fatal errors (send to DLQ immediately)."""
    pass

@logger.inject_lambda_context
@tracer.capture_lambda_handler
def lambda_handler(event, context: LambdaContext):
    try:
        # Process event
        result = process_event(event)
        logger.info("Event processed successfully", extra={"event_id": event['id']})
        return result
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        
        # Throttling errors - retry with backoff
        if error_code in ['ProvisionedThroughputExceededException', 'ThrottlingException']:
            logger.warning("Throttling detected, will retry", extra={"error": str(e)})
            raise RetryableException(f"Throttling: {error_code}") from e
        
        # Validation errors - don't retry
        elif error_code in ['ValidationException', 'ConditionalCheckFailedException']:
            logger.error("Validation error, sending to DLQ", extra={"error": str(e)})
            raise NonRetryableException(f"Validation failed: {error_code}") from e
        
        # Unknown errors - retry
        else:
            logger.error("Unknown error, will retry", extra={"error": str(e)})
            raise RetryableException(f"Unknown error: {error_code}") from e
    
    except Exception as e:
        logger.exception("Unexpected error", extra={"event": event})
        raise RetryableException("Unexpected error") from e
```

**EventBridge Retry Policy:**

```json
{
  "RetryPolicy": {
    "MaximumRetryAttempts": 3,
    "MaximumEventAge": 3600
  },
  "DeadLetterConfig": {
    "Arn": "arn:aws:sqs:us-east-1:123456789012:ingest-lambda-dlq"
  }
}
```

**Exponential Backoff Schedule:**

| Attempt | Delay | Jitter | Max Delay |
|---------|-------|--------|-----------|
| 1 | 0s | - | - |
| 2 | 1s | ±200ms | 1.2s |
| 3 | 2s | ±400ms | 2.4s |
| 4 | 4s | ±800ms | 4.8s |
| DLQ | - | - | - |

---

## DynamoDB Schema and Access Patterns

### Single-Table Design

**Table Name:** `data-pipeline-table`

**Primary Key Structure:**

```
PK (Partition Key): <ENTITY_TYPE>#<ENTITY_ID>
SK (Sort Key): <METADATA_TYPE>#<TIMESTAMP>

Example:
PK: ORDER#order-98765
SK: METADATA#2025-10-05T14:32:15.123Z
```

**Entity Types and Access Patterns:**

| Entity | PK Pattern | SK Pattern | GSI |
|--------|-----------|-----------|-----|
| Order | `ORDER#<orderId>` | `METADATA#<timestamp>` | GSI1 (by customer) |
| Customer | `CUSTOMER#<customerId>` | `PROFILE#<version>` | - |
| Event Log | `EVENT#<eventId>` | `LOG#<timestamp>` | GSI2 (by source) |
| Aggregation | `AGG#<dimension>#<date>` | `METRIC#<metricName>` | - |

**Table Schema (CDK):**

```typescript
// infrastructure/cdk/lib/dynamodb-stack.ts
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as cdk from 'aws-cdk-lib';

export class DynamoDBStack extends cdk.Stack {
  public readonly table: dynamodb.Table;

  constructor(scope: cdk.App, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    this.table = new dynamodb.Table(this, 'DataPipelineTable', {
      tableName: 'data-pipeline-table',
      partitionKey: {
        name: 'PK',
        type: dynamodb.AttributeType.STRING
      },
      sortKey: {
        name: 'SK',
        type: dynamodb.AttributeType.STRING
      },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      
      // Point-in-time recovery for compliance
      pointInTimeRecovery: true,
      
      // Encryption at rest
      encryption: dynamodb.TableEncryption.AWS_MANAGED,
      
      // DynamoDB Streams for change data capture
      stream: dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
      
      // TTL for automatic data expiration
      timeToLiveAttribute: 'ttl',
      
      // Deletion protection
      deletionProtection: true,
      
      // Backup configuration
      pointInTimeRecovery: true,
    });

    // GSI 1: Query by customer
    this.table.addGlobalSecondaryIndex({
      indexName: 'GSI1',
      partitionKey: {
        name: 'GSI1PK',
        type: dynamodb.AttributeType.STRING
      },
      sortKey: {
        name: 'GSI1SK',
        type: dynamodb.AttributeType.STRING
      },
      projectionType: dynamodb.ProjectionType.ALL
    });

    // GSI 2: Query by event source and timestamp
    this.table.addGlobalSecondaryIndex({
      indexName: 'GSI2',
      partitionKey: {
        name: 'GSI2PK',
        type: dynamodb.AttributeType.STRING
      },
      sortKey: {
        name: 'GSI2SK',
        type: dynamodb.AttributeType.STRING
      },
      projectionType: dynamodb.ProjectionType.KEYS_ONLY
    });

    // Auto-scaling for provisioned mode (optional)
    // Commented out for on-demand mode
    /*
    const readScaling = this.table.autoScaleReadCapacity({
      minCapacity: 5,
      maxCapacity: 500
    });
    readScaling.scaleOnUtilization({
      targetUtilizationPercent: 70
    });
    */
  }
}
```

**Example Item:**

```json
{
  "PK": "ORDER#order-98765",
  "SK": "METADATA#2025-10-05T14:32:15.123Z",
  "GSI1PK": "CUSTOMER#cust-54321",
  "GSI1SK": "ORDER#2025-10-05",
  "GSI2PK": "SOURCE#api-gateway",
  "GSI2SK": "2025-10-05T14:32:15.123Z",
  "entityType": "order",
  "entityId": "order-98765",
  "customerId": "cust-54321",
  "amount": 149.99,
  "currency": "USD",
  "status": "completed",
  "createdAt": "2025-10-05T14:32:15.123Z",
  "updatedAt": "2025-10-05T14:32:15.123Z",
  "ttl": 1762636335,
  "version": 1
}
```

### Access Patterns Implementation

**Pattern 1: Get Order by ID**

```python
def get_order(order_id: str):
    response = table.get_item(
        Key={
            'PK': f'ORDER#{order_id}',
            'SK': 'METADATA#latest'
        },
        ConsistentRead=False  # Eventual consistency OK
    )
    return response.get('Item')
```

**Pattern 2: Query Orders by Customer**

```python
def get_customer_orders(customer_id: str, limit: int = 20):
    response = table.query(
        IndexName='GSI1',
        KeyConditionExpression='GSI1PK = :pk',
        ExpressionAttributeValues={
            ':pk': f'CUSTOMER#{customer_id}'
        },
        Limit=limit,
        ScanIndexForward=False  # Latest first
    )
    return response.get('Items', [])
```

**Pattern 3: Write with Conditional Check (Idempotency)**

```python
def write_order_idempotent(order_data: dict):
    try:
        table.put_item(
            Item=order_data,
            ConditionExpression='attribute_not_exists(PK)',
            ReturnValues='NONE'
        )
        return {'status': 'created'}
    except ClientError as e:
        if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
            # Already exists - idempotent behavior
            return {'status': 'duplicate'}
        raise
```

### Capacity Planning

**On-Demand Mode (Recommended):**

- Automatically scales to workload
- Pay per request ($1.25 per million writes, $0.25 per million reads)
- No capacity planning required
- Instant scale to 2x previous peak

**Provisioned Mode (Cost Optimization):**

| Metric | Baseline | Peak | Burst |
|--------|----------|------|-------|
| Write Capacity Units (WCU) | 500 | 2,000 | 5,000 |
| Read Capacity Units (RCU) | 100 | 500 | 1,000 |
| Auto-scaling Target | 70% | - | - |

**Cost Comparison:**

```
On-Demand (500 events/sec):
- Writes: 500 * 86400 * 30 = 1.296B writes/month
- Cost: 1.296B * $1.25/1M = $1,620/month

Provisioned (500 WCU, 100 RCU):
- WCU Cost: 500 * $0.00065/hr * 730hr = $237/month
- RCU Cost: 100 * $0.00013/hr * 730hr = $95/month
- Total: $332/month

Recommendation: Start with on-demand, switch to provisioned when traffic is predictable.
```

---

## Summary

This component design provides:
- ✅ **Schema validation** with EventBridge Schema Registry
- ✅ **Idempotent processing** with DynamoDB persistence
- ✅ **Cold start mitigation** with provisioned concurrency
- ✅ **Error handling** with DLQs and exponential backoff
- ✅ **Flexible access patterns** with single-table design
- ✅ **Cost-optimized** with on-demand billing

**Next Steps:**
- [Non-Functional Requirements →](03-non-functional-requirements.md)
- [Lambda Handler Implementation →](../src/handlers/ingest/handler.py)
