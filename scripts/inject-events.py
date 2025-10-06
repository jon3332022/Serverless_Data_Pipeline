"""
Demo script to inject test events into the data pipeline.

Usage:
    python inject-events.py --rate 100 --duration 60
    python inject-events.py --rate 500 --duration 300 --event-type data.created
    
Features:
- Configurable event rate and duration
- Realistic event payloads with random data
- Progress tracking and metrics
- CloudWatch metrics emission
"""

import argparse
import json
import time
import uuid
import random
from datetime import datetime, timezone
from typing import Dict, List
import boto3
from concurrent.futures import ThreadPoolExecutor, as_completed

# Initialize AWS clients
events_client = boto3.client('events')
cloudwatch = boto3.client('cloudwatch')

# Event bus name (override with --event-bus)
DEFAULT_EVENT_BUS = 'data-pipeline-event-bus'

# Sample data for realistic event generation
SOURCES = ['api-gateway', 'iot-core', 's3-upload', 'batch-import']
EVENT_TYPES = ['data.created', 'data.updated', 'data.deleted']
ENTITY_TYPES = ['order', 'customer', 'product', 'transaction']
CURRENCIES = ['USD', 'EUR', 'GBP', 'JPY']


def generate_event(
    source: str = None,
    event_type: str = None,
    entity_type: str = None
) -> Dict:
    """
    Generate a realistic test event.
    
    Args:
        source: Event source (optional, random if not provided)
        event_type: Event type (optional, random if not provided)
        entity_type: Entity type (optional, random if not provided)
        
    Returns:
        dict: Event payload matching schema v1.0
    """
    event_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc).isoformat()
    
    source = source or random.choice(SOURCES)
    event_type = event_type or random.choice(EVENT_TYPES)
    entity_type = entity_type or random.choice(ENTITY_TYPES)
    
    # Generate entity-specific payload
    if entity_type == 'order':
        payload = {
            'customerId': f'cust-{random.randint(1000, 9999)}',
            'amount': round(random.uniform(10.0, 1000.0), 2),
            'currency': random.choice(CURRENCIES),
            'items': [
                {
                    'sku': f'PROD-{random.randint(100, 999)}',
                    'quantity': random.randint(1, 10),
                    'price': round(random.uniform(5.0, 500.0), 2)
                }
                for _ in range(random.randint(1, 5))
            ]
        }
    elif entity_type == 'customer':
        payload = {
            'email': f'user{random.randint(1000, 9999)}@example.com',
            'name': f'Test User {random.randint(1, 1000)}',
            'tier': random.choice(['bronze', 'silver', 'gold', 'platinum'])
        }
    elif entity_type == 'product':
        payload = {
            'sku': f'PROD-{random.randint(1000, 9999)}',
            'name': f'Product {random.randint(1, 1000)}',
            'price': round(random.uniform(10.0, 1000.0), 2),
            'category': random.choice(['electronics', 'clothing', 'books', 'food'])
        }
    else:  # transaction
        payload = {
            'transactionId': f'txn-{uuid.uuid4()}',
            'amount': round(random.uniform(10.0, 10000.0), 2),
            'status': random.choice(['pending', 'completed', 'failed'])
        }
    
    return {
        'version': '1.0',
        'id': event_id,
        'timestamp': timestamp,
        'source': source,
        'eventType': event_type,
        'correlationId': str(uuid.uuid4()),
        'metadata': {
            'sourceIp': f'{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}',
            'userId': f'user-{random.randint(1000, 9999)}',
            'apiVersion': 'v2',
            'region': 'us-east-1'
        },
        'data': {
            'entityId': f'{entity_type}-{random.randint(10000, 99999)}',
            'entityType': entity_type,
            'payload': payload
        }
    }


def send_event(event: Dict, event_bus: str) -> bool:
    """
    Send event to EventBridge.
    
    Args:
        event: Event payload
        event_bus: EventBridge bus name
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        response = events_client.put_events(
            Entries=[
                {
                    'Source': event['source'],
                    'DetailType': event['eventType'],
                    'Detail': json.dumps(event),
                    'EventBusName': event_bus
                }
            ]
        )
        
        # Check for failures
        if response['FailedEntryCount'] > 0:
            print(f"Failed to send event: {response['Entries'][0].get('ErrorMessage')}")
            return False
        
        return True
        
    except Exception as e:
        print(f"Error sending event: {str(e)}")
        return False


def emit_metrics(
    successful: int,
    failed: int,
    duration: float,
    rate: int
):
    """
    Emit custom CloudWatch metrics.
    
    Args:
        successful: Number of successful events
        failed: Number of failed events
        duration: Total duration in seconds
        rate: Target event rate
    """
    try:
        cloudwatch.put_metric_data(
            Namespace='DataPipeline/LoadTest',
            MetricData=[
                {
                    'MetricName': 'EventsInjected',
                    'Value': successful,
                    'Unit': 'Count',
                    'Timestamp': datetime.now(timezone.utc)
                },
                {
                    'MetricName': 'InjectionErrors',
                    'Value': failed,
                    'Unit': 'Count',
                    'Timestamp': datetime.now(timezone.utc)
                },
                {
                    'MetricName': 'InjectionRate',
                    'Value': successful / duration if duration > 0 else 0,
                    'Unit': 'Count/Second',
                    'Timestamp': datetime.now(timezone.utc)
                },
                {
                    'MetricName': 'TargetRate',
                    'Value': rate,
                    'Unit': 'Count/Second',
                    'Timestamp': datetime.now(timezone.utc)
                }
            ]
        )
    except Exception as e:
        print(f"Warning: Failed to emit metrics: {str(e)}")


def inject_events(
    rate: int,
    duration: int,
    event_bus: str,
    event_type: str = None,
    source: str = None,
    entity_type: str = None,
    workers: int = 10
):
    """
    Inject events at specified rate for specified duration.
    
    Args:
        rate: Events per second
        duration: Duration in seconds
        event_bus: EventBridge bus name
        event_type: Optional event type filter
        source: Optional source filter
        entity_type: Optional entity type filter
        workers: Number of parallel workers
    """
    print(f"\n🚀 Starting event injection...")
    print(f"   Rate: {rate} events/sec")
    print(f"   Duration: {duration} seconds")
    print(f"   Total events: {rate * duration}")
    print(f"   Event bus: {event_bus}")
    print(f"   Workers: {workers}\n")
    
    total_events = rate * duration
    batch_size = rate  # Send 'rate' events per second
    interval = 1.0  # 1 second between batches
    
    start_time = time.time()
    successful = 0
    failed = 0
    
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for batch_num in range(duration):
            batch_start = time.time()
            
            # Generate events for this batch
            events = [
                generate_event(source, event_type, entity_type)
                for _ in range(batch_size)
            ]
            
            # Submit events to thread pool
            futures = [
                executor.submit(send_event, event, event_bus)
                for event in events
            ]
            
            # Wait for batch to complete
            for future in as_completed(futures):
                if future.result():
                    successful += 1
                else:
                    failed += 1
            
            # Progress update
            elapsed = time.time() - start_time
            current_rate = successful / elapsed if elapsed > 0 else 0
            progress = ((batch_num + 1) / duration) * 100
            
            print(
                f"⏱️  Batch {batch_num + 1}/{duration} | "
                f"Progress: {progress:.1f}% | "
                f"Sent: {successful} | "
                f"Failed: {failed} | "
                f"Rate: {current_rate:.1f} events/sec"
            )
            
            # Sleep to maintain rate (account for processing time)
            batch_duration = time.time() - batch_start
            sleep_time = max(0, interval - batch_duration)
            if sleep_time > 0:
                time.sleep(sleep_time)
    
    # Final metrics
    total_duration = time.time() - start_time
    actual_rate = successful / total_duration
    
    print(f"\n✅ Event injection completed!")
    print(f"   Successful: {successful}")
    print(f"   Failed: {failed}")
    print(f"   Success rate: {(successful / (successful + failed)) * 100:.2f}%")
    print(f"   Actual rate: {actual_rate:.1f} events/sec")
    print(f"   Duration: {total_duration:.1f} seconds\n")
    
    # Emit CloudWatch metrics
    emit_metrics(successful, failed, total_duration, rate)


def main():
    parser = argparse.ArgumentParser(
        description='Inject test events into data pipeline'
    )
    parser.add_argument(
        '--rate',
        type=int,
        default=100,
        help='Events per second (default: 100)'
    )
    parser.add_argument(
        '--duration',
        type=int,
        default=60,
        help='Duration in seconds (default: 60)'
    )
    parser.add_argument(
        '--event-bus',
        type=str,
        default=DEFAULT_EVENT_BUS,
        help=f'EventBridge bus name (default: {DEFAULT_EVENT_BUS})'
    )
    parser.add_argument(
        '--event-type',
        type=str,
        choices=EVENT_TYPES,
        help='Event type filter (optional)'
    )
    parser.add_argument(
        '--source',
        type=str,
        choices=SOURCES,
        help='Event source filter (optional)'
    )
    parser.add_argument(
        '--entity-type',
        type=str,
        choices=ENTITY_TYPES,
        help='Entity type filter (optional)'
    )
    parser.add_argument(
        '--workers',
        type=int,
        default=10,
        help='Number of parallel workers (default: 10)'
    )
    parser.add_argument(
        '--sample',
        action='store_true',
        help='Print a sample event and exit'
    )
    
    args = parser.parse_args()
    
    # Sample mode
    if args.sample:
        event = generate_event(args.source, args.event_type, args.entity_type)
        print(json.dumps(event, indent=2))
        return
    
    # Inject events
    inject_events(
        rate=args.rate,
        duration=args.duration,
        event_bus=args.event_bus,
        event_type=args.event_type,
        source=args.source,
        entity_type=args.entity_type,
        workers=args.workers
    )


if __name__ == '__main__':
    main()
