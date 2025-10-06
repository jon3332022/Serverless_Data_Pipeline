# 1. High-Level Architecture

## Overview

This serverless data pipeline is designed as an event-driven, highly available system that processes data events at scale using AWS managed services. The architecture prioritizes resilience, observability, and cost-efficiency while maintaining 99.99% uptime SLOs.

## Architecture Diagram

```mermaid
flowchart TB
    subgraph External["External Systems"]
        API[API Gateway<br/>REST/WebSocket]
        IoT[IoT Core<br/>Device Events]
        S3Events[S3 Event<br/>Notifications]
        Custom[Custom Event<br/>Producers]
    end

    subgraph EventBus["Event Backbone"]
        EB[Amazon EventBridge<br/>Custom Event Bus]
        Schema[Schema Registry<br/>Event Validation]
    end

    subgraph Processing["Processing Layer - Multi-AZ"]
        subgraph AZ1["Availability Zone 1"]
            L1[Lambda: Ingest<br/>Handler]
            L2[Lambda: Transform<br/>Handler]
        end
        
        subgraph AZ2["Availability Zone 2"]
            L3[Lambda: Enrich<br/>Handler]
            L4[Lambda: Analytics<br/>Handler]
        end
        
        subgraph AZ3["Availability Zone 3"]
            L5[Lambda: Archive<br/>Handler]
        end
    end

    subgraph Storage["Storage Layer - Multi-AZ"]
        DDB[(DynamoDB Table<br/>On-Demand<br/>Global Tables)]
        S3[(S3 Bucket<br/>Archive/Analytics)]
    end

    subgraph ErrorHandling["Error Handling & Resilience"]
        DLQ1[DLQ: Ingest Failures<br/>SQS]
        DLQ2[DLQ: Processing Failures<br/>SQS]
        Replay[EventBridge Archive<br/>& Replay]
    end

    subgraph Observability["Observability Stack"]
        CW[CloudWatch<br/>Logs & Metrics]
        XRay[X-Ray<br/>Distributed Tracing]
        Dash[CloudWatch<br/>Dashboards]
        Alarms[CloudWatch<br/>Alarms → SNS]
    end

    subgraph Security["Security & Compliance"]
        IAM[IAM Roles<br/>Least Privilege]
        KMS[KMS Keys<br/>Encryption]
        Secrets[Secrets Manager<br/>API Keys]
        VPC[VPC Endpoints<br/>Private Access]
    end

    %% Event Flow
    API --> EB
    IoT --> EB
    S3Events --> EB
    Custom --> EB
    
    EB --> Schema
    Schema --> L1
    Schema --> L2
    
    L1 --> DDB
    L1 --> EB
    L2 --> L3
    L3 --> L4
    L4 --> DDB
    L4 --> S3
    L5 --> S3
    
    %% Error Handling
    L1 -.->|Failure| DLQ1
    L2 -.->|Failure| DLQ2
    L3 -.->|Failure| DLQ2
    EB --> Replay
    
    %% Observability
    L1 --> CW
    L2 --> CW
    L3 --> CW
    L1 --> XRay
    L2 --> XRay
    CW --> Dash
    CW --> Alarms
    
    %% Security
    L1 -.->|Use| IAM
    L1 -.->|Use| KMS
    L1 -.->|Use| Secrets
    DDB -.->|Access| VPC

    style EB fill:#FF9900
    style DDB fill:#3B48CC
    style L1 fill:#FF9900
    style L2 fill:#FF9900
    style L3 fill:#FF9900
    style CW fill:#E7157B
    style DLQ1 fill:#FF4F8B
    style DLQ2 fill:#FF4F8B
```

## Component Interactions

### Event Flow (Happy Path)

```mermaid
sequenceDiagram
    participant Producer as Event Producer
    participant EB as EventBridge
    participant Schema as Schema Registry
    participant Lambda as Lambda Handler
    participant DDB as DynamoDB
    participant CW as CloudWatch
    participant XRay as X-Ray

    Producer->>EB: Put Event
    EB->>Schema: Validate Schema
    Schema-->>EB: Valid ✓
    
    EB->>Lambda: Trigger (Async)
    activate Lambda
    Lambda->>XRay: Start Trace Segment
    Lambda->>Lambda: Check Idempotency Key
    Lambda->>DDB: Query Idempotency Table
    DDB-->>Lambda: Not Processed
    
    Lambda->>Lambda: Process Event
    Lambda->>DDB: Write Data (Conditional)
    DDB-->>Lambda: Success
    
    Lambda->>DDB: Update Idempotency Record
    Lambda->>CW: Emit Metrics
    Lambda->>XRay: End Trace Segment
    deactivate Lambda
    
    Lambda-->>EB: Emit Processed Event
```

### Error Handling Flow

```mermaid
sequenceDiagram
    participant EB as EventBridge
    participant Lambda as Lambda Handler
    participant DLQ as Dead Letter Queue
    participant Alarm as CloudWatch Alarm
    participant SNS as SNS Topic
    participant Engineer as On-Call Engineer

    EB->>Lambda: Trigger Event
    activate Lambda
    Lambda->>Lambda: Processing Error
    Lambda-->>EB: Failure (RetryableException)
    deactivate Lambda
    
    EB->>Lambda: Retry 1 (Exponential Backoff)
    Lambda-->>EB: Failure
    
    EB->>Lambda: Retry 2
    Lambda-->>EB: Failure
    
    EB->>DLQ: Send to DLQ (after 3 retries)
    DLQ->>Alarm: Trigger Alarm (Threshold: >10 msgs/5min)
    Alarm->>SNS: Publish Alert
    SNS->>Engineer: Page/Email/Slack
    
    Engineer->>DLQ: Investigate Messages
    Engineer->>EB: Replay from Archive (if needed)
```

## Key Architectural Decisions

### 1. **EventBridge vs. SQS vs. Kinesis**

**Choice: EventBridge**

**Rationale:**
- Native event filtering and routing (reduces Lambda invocations)
- Schema registry for contract validation
- Built-in archive and replay (operational safety)
- Pay-per-event model (cost-effective for 500 events/sec)
- Event-driven integration with 20+ AWS services

**Trade-offs:**
- SQS: Better for pure queue workloads, FIFO guarantees
- Kinesis: Better for ordered stream processing, 24hr replay
- EventBridge: Best for routing, filtering, fan-out patterns

### 2. **DynamoDB Single-Table vs. Multi-Table**

**Choice: Single-Table Design**

**Rationale:**
- Fewer connections (Lambda connection pooling)
- Atomic transactions across entity types
- Simplified capacity planning
- Cost efficiency (fewer WCU/RCU allocations)

**Trade-offs:**
- Requires careful schema design (composite keys, GSIs)
- Less intuitive for developers new to NoSQL
- Migration complexity if entities diverge

See [02-component-design.md](02-component-design.md#dynamodb-schema) for detailed schema.

### 3. **Lambda Concurrency Model**

**Choice: Reserved + Provisioned Concurrency**

**Configuration:**
- Reserved: 500 (prevents throttling other workloads)
- Provisioned: 100 (warm instances for P95 latency)
- Remaining: Burst to 1,000 (regional default)

**Rationale:**
- Predictable P95/P99 latency (no cold starts for 80% of traffic)
- Cost-optimized (provisioned only for baseline load)
- Burst capacity for traffic spikes

### 4. **Data Consistency Model**

**Choice: Eventual Consistency with Conditional Writes**

**Implementation:**
- Idempotency keys (UUID v7 with timestamp)
- Conditional writes (`attribute_not_exists(pk)`)
- DynamoDB Streams for downstream consistency

**Rationale:**
- DynamoDB's eventual consistency is < 1 second (acceptable for analytics)
- Conditional writes prevent duplicates
- Streams enable CQRS patterns for read replicas

## High Availability Design

### Multi-AZ Deployment

| Component | Availability Zones | Failover |
|-----------|-------------------|----------|
| EventBridge | 3 AZs (automatic) | Transparent |
| Lambda | 2-3 AZs (automatic) | Automatic retry |
| DynamoDB | 3 AZs (automatic) | < 1s failover |
| CloudWatch | Regional | N/A |

### Failure Scenarios

#### 1. **Single AZ Failure**
- **Impact:** None (all services multi-AZ)
- **MTTR:** 0 (automatic)
- **Procedure:** Monitor CloudWatch for regional metrics

#### 2. **Lambda Throttling**
- **Impact:** Increased latency, retry storms
- **MTTR:** < 5 minutes
- **Procedure:** 
  1. Increase reserved concurrency (auto-scaling alarm)
  2. Analyze burst traffic source
  3. Implement rate limiting at API Gateway

See [09-operational-runbook.md](09-operational-runbook.md) for detailed procedures.

#### 3. **DynamoDB Hot Partition**
- **Impact:** Throttled writes (400 WCU/partition)
- **MTTR:** < 10 minutes
- **Procedure:**
  1. Switch to on-demand mode (if provisioned)
  2. Implement write sharding (add suffix to PK)
  3. Review access patterns in DAX

#### 4. **Duplicate Events**
- **Impact:** None (idempotency handles)
- **MTTR:** N/A
- **Detection:** CloudWatch metric `DuplicateEventsDetected`

## Scalability Targets

| Metric | Current | Target (6 months) | Max Capacity |
|--------|---------|-------------------|--------------|
| Events/sec | 500 | 2,000 | 10,000 |
| Lambda Concurrency | 100 provisioned | 400 provisioned | 3,000 (soft limit) |
| DynamoDB Throughput | On-demand | On-demand | 40,000 WCU/RCU |
| Storage (DynamoDB) | 100 GB | 500 GB | Unlimited |
| Storage (S3 Archive) | 1 TB | 10 TB | Unlimited |

## Data Flow Patterns

### 1. **Ingest → Store (Real-time)**
```
API Gateway → EventBridge → Lambda (Ingest) → DynamoDB
Latency: P95 < 150ms
```

### 2. **Ingest → Transform → Store (Batch)**
```
S3 Upload → EventBridge → Lambda (Transform) → Lambda (Enrich) → DynamoDB + S3
Latency: P95 < 800ms
```

### 3. **Archive → Replay (Disaster Recovery)**
```
EventBridge Archive (14 days) → Manual Replay → Lambda → DynamoDB
RPO: 0 (archive on write), RTO: < 30 minutes
```

## Network Architecture

### VPC Configuration (Optional for Enhanced Security)

```
VPC: 10.0.0.0/16
├── Private Subnet 1 (us-east-1a): 10.0.1.0/24
├── Private Subnet 2 (us-east-1b): 10.0.2.0/24
├── Private Subnet 3 (us-east-1c): 10.0.3.0/24
└── VPC Endpoints:
    ├── DynamoDB (Gateway Endpoint)
    ├── S3 (Gateway Endpoint)
    ├── EventBridge (Interface Endpoint)
    ├── Secrets Manager (Interface Endpoint)
    └── CloudWatch Logs (Interface Endpoint)
```

**Note:** Lambda functions run in VPC only if required for private resource access (e.g., RDS, ElastiCache). Default deployment is **non-VPC** for cost and cold start optimization.

## Event Schema Versioning Strategy

```mermaid
graph LR
    V1[Event Schema v1.0] -->|Compatible Change| V1_1[Event Schema v1.1]
    V1_1 -->|Breaking Change| V2[Event Schema v2.0]
    
    V1 --> Handler1[Lambda Handler v1]
    V1_1 --> Handler1
    V2 --> Handler2[Lambda Handler v2]
    
    Handler1 -.->|Deprecated| Archive[Archive After 6 Months]
    Handler2 --> Active[Active Production]
```

**Versioning Rules:**
1. Use semantic versioning (`1.0.0`, `1.1.0`, `2.0.0`)
2. Backward-compatible changes increment minor version
3. Breaking changes increment major version
4. EventBridge routes both versions during migration (6-month overlap)
5. Schema Registry enforces validation

See [02-component-design.md](02-component-design.md#event-schema) for JSON Schema examples.

## Summary

This architecture provides:
- ✅ **99.99% availability** through multi-AZ deployment
- ✅ **Horizontal scalability** to 10,000 events/sec
- ✅ **Sub-second latency** (P95 < 150ms for ingestion)
- ✅ **Automatic failover** with zero manual intervention
- ✅ **Cost efficiency** at ~$845/month for 500 events/sec
- ✅ **Operational simplicity** with 100% managed services

**Next Steps:**
- [Component Design →](02-component-design.md)
- [Implementation Examples →](../src/handlers/ingest/)
