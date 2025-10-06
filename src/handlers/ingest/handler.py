"""
Data Pipeline Ingest Lambda Handler

Production-ready Lambda function for ingesting events into DynamoDB with:
- Idempotency using AWS Powertools
- Structured logging and tracing
- Schema validation
- Error handling with DLQ routing
- Custom metrics emission

Author: Data Platform Team
Version: 1.0.0
"""

import json
import os
import time
from datetime import datetime
from typing import Dict, Any
from uuid import UUID

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from aws_lambda_powertools import Logger, Tracer, Metrics
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    idempotent,
)
from aws_lambda_powertools.utilities.validation import validate


# Initialize AWS Powertools
logger = Logger(service="data-pipeline-ingest")
tracer = Tracer(service="data-pipeline-ingest")
metrics = Metrics(namespace="DataPipeline", service="IngestHandler")

# Initialize AWS clients (reused across invocations)
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['TABLE_NAME'])
event_bridge = boto3.client('events')

# Configure idempotency
persistence_layer = DynamoDBPersistenceLayer(
    table_name=os.environ.get('IDEMPOTENCY_TABLE_NAME', 'data-pipeline-idempotency')
)


class EventValidationError(Exception):
    """Raised when event validation fails (non-retryable)."""
    pass


class RetryableError(Exception):
    """Raised for transient errors that should be retried."""
    pass


def validate_event(event: Dict[str, Any]) -> None:
    """
    Validate event structure and required fields.
    
    Args:
        event: Event payload from EventBridge
        
    Raises:
        EventValidationError: If validation fails
    """
    required_fields = ['version', 'id', 'timestamp', 'source', 'eventType', 'data']
    
    for field in required_fields:
        if field not in event:
            raise EventValidationError(f"Missing required field: {field}")
    
    # Validate version
    if event['version'] != '1.0':
        raise EventValidationError(f"Unsupported schema version: {event['version']}")
    
    # Validate UUID format
    try:
        UUID(event['id'])
    except ValueError:
        raise EventValidationError(f"Invalid UUID format: {event['id']}")
    
    # Validate timestamp
    try:
        datetime.fromisoformat(event['timestamp'].replace('Z', '+00:00'))
    except ValueError:
        raise EventValidationError(f"Invalid timestamp format: {event['timestamp']}")
    
    # Validate data payload
    if 'entityId' not in event['data'] or 'entityType' not in event['data']:
        raise EventValidationError("Missing required data fields: entityId, entityType")


@tracer.capture_method
def write_to_dynamodb(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Write event to DynamoDB with conditional check for idempotency.
    
    Args:
        event: Validated event payload
        
    Returns:
        dict: Result with status (created or duplicate)
        
    Raises:
        RetryableError: For throttling or service errors
    """
    entity_type = event['data']['entityType']
    entity_id = event['data']['entityId']
    timestamp = event['timestamp']
    
    item = {
        'PK': f"{entity_type.upper()}#{entity_id}",
        'SK': f"METADATA#{timestamp}",
        'GSI1PK': f"SOURCE#{event['source']}",
        'GSI1SK': timestamp,
        'eventId': event['id'],
        'eventType': event['eventType'],
        'source': event['source'],
        'timestamp': timestamp,
        'data': event['data'],
        'metadata': event.get('metadata', {}),
        'processedAt': datetime.utcnow().isoformat(),
        'ttl': int(time.time()) + (90 * 24 * 60 * 60),  # 90 days TTL
        'version': 1
    }
    
    try:
        # Conditional write - fails if PK already exists (idempotency)
        table.put_item(
            Item=item,
            ConditionExpression=Attr('PK').not_exists()
        )
        
        logger.info(
            "Event written to DynamoDB",
            extra={
                "event_id": event['id'],
                "entity_type": entity_type,
                "entity_id": entity_id,
                "status": "created"
            }
        )
        
        return {"status": "created", "duplicate": False}
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        
        if error_code == 'ConditionalCheckFailedException':
            # Already exists - this is expected for retries
            logger.warning(
                "Duplicate event detected (idempotent behavior)",
                extra={"event_id": event['id']}
            )
            metrics.add_metric(name="DuplicateEvents", unit=MetricUnit.Count, value=1)
            return {"status": "duplicate", "duplicate": True}
        
        elif error_code in ['ProvisionedThroughputExceededException', 'ThrottlingException']:
            logger.warning("DynamoDB throttling, will retry", extra={"error": str(e)})
            metrics.add_metric(name="DynamoDBThrottling", unit=MetricUnit.Count, value=1)
            raise RetryableError(f"DynamoDB throttling: {error_code}") from e
        
        elif error_code == 'ServiceUnavailable':
            logger.error("DynamoDB unavailable, will retry", extra={"error": str(e)})
            metrics.add_metric(name="DynamoDBErrors", unit=MetricUnit.Count, value=1)
            raise RetryableError(f"DynamoDB service unavailable") from e
        
        else:
            logger.error("Unexpected DynamoDB error", extra={"error": str(e)})
            raise


@tracer.capture_method
def emit_processed_event(event: Dict[str, Any]) -> None:
    """
    Emit processed event to EventBridge for downstream consumers.
    
    Args:
        event: Original event payload
    """
    try:
        processed_event = {
            'Source': 'data-pipeline.ingest',
            'DetailType': 'data.processed',
            'Detail': json.dumps({
                'originalEventId': event['id'],
                'entityType': event['data']['entityType'],
                'entityId': event['data']['entityId'],
                'processedAt': datetime.utcnow().isoformat(),
                'source': event['source']
            }),
            'EventBusName': os.environ.get('EVENT_BUS_NAME', 'data-pipeline-event-bus')
        }
        
        event_bridge.put_events(Entries=[processed_event])
        
        logger.info(
            "Processed event emitted to EventBridge",
            extra={"original_event_id": event['id']}
        )
        
    except ClientError as e:
        logger.error(
            "Failed to emit processed event",
            extra={"error": str(e), "event_id": event['id']}
        )
        # Don't fail the Lambda - event is already in DynamoDB


@logger.inject_lambda_context(log_event=True)
@tracer.capture_lambda_handler
@metrics.log_metrics(capture_cold_start_metric=True)
def lambda_handler(event: Dict[str, Any], context: LambdaContext) -> Dict[str, Any]:
    """
    Main Lambda handler for event ingestion.
    
    Process flow:
    1. Validate event structure
    2. Write to DynamoDB (idempotent)
    3. Emit processed event to EventBridge
    4. Return success response
    
    Args:
        event: EventBridge event payload
        context: Lambda context
        
    Returns:
        dict: Processing result
        
    Raises:
        EventValidationError: For invalid events (sent to DLQ)
        RetryableError: For transient errors (Lambda retries)
    """
    start_time = time.time()
    
    try:
        # Extract detail from EventBridge envelope
        detail = event.get('detail', event)
        
        # Log request metadata
        logger.info(
            "Processing event",
            extra={
                "event_id": detail.get('id'),
                "event_type": detail.get('eventType'),
                "source": detail.get('source'),
                "request_id": context.request_id
            }
        )
        
        # Validate event schema
        validate_event(detail)
        metrics.add_metric(name="EventsValidated", unit=MetricUnit.Count, value=1)
        
        # Write to DynamoDB (idempotent)
        result = write_to_dynamodb(detail)
        
        # Emit metrics
        if result['duplicate']:
            metrics.add_metric(name="DuplicateEvents", unit=MetricUnit.Count, value=1)
        else:
            metrics.add_metric(name="EventsProcessed", unit=MetricUnit.Count, value=1)
        
        # Emit processed event for downstream consumers
        if not result['duplicate']:
            emit_processed_event(detail)
        
        # Calculate and emit latency metric
        duration_ms = (time.time() - start_time) * 1000
        metrics.add_metric(name="ProcessingLatency", unit=MetricUnit.Milliseconds, value=duration_ms)
        
        logger.info(
            "Event processed successfully",
            extra={
                "event_id": detail.get('id'),
                "status": result['status'],
                "duration_ms": duration_ms
            }
        )
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'status': result['status'],
                'eventId': detail.get('id'),
                'duplicate': result['duplicate']
            })
        }
        
    except EventValidationError as e:
        # Non-retryable error - send to DLQ
        logger.error(
            "Event validation failed",
            extra={"error": str(e), "event": event}
        )
        metrics.add_metric(name="ValidationErrors", unit=MetricUnit.Count, value=1)
        
        # Re-raise to send to DLQ
        raise EventValidationError(f"Validation failed: {str(e)}") from e
        
    except RetryableError as e:
        # Retryable error - Lambda will retry
        logger.warning(
            "Retryable error encountered",
            extra={"error": str(e), "event_id": event.get('detail', {}).get('id')}
        )
        metrics.add_metric(name="RetryableErrors", unit=MetricUnit.Count, value=1)
        
        # Re-raise for Lambda retry
        raise
        
    except Exception as e:
        # Unexpected error - log and send to DLQ
        logger.exception(
            "Unexpected error processing event",
            extra={"event": event}
        )
        metrics.add_metric(name="UnexpectedErrors", unit=MetricUnit.Count, value=1)
        
        # Re-raise as non-retryable to send to DLQ
        raise EventValidationError(f"Unexpected error: {str(e)}") from e
