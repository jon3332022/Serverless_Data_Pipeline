# 8. Cost and Capacity Planning

## Monthly Cost Estimation

### Base Scenario: 500 events/sec sustained (24/7)

#### Calculation Assumptions
- **Events per month:** 500 events/sec × 86,400 sec/day × 30 days = 1.296 billion events
- **Average event size:** 2 KB
- **Lambda duration:** 50ms average (P95: 100ms)
- **DynamoDB item size:** 2 KB average

---

### AWS Service Costs

#### 1. Amazon EventBridge

**Pricing:** $1.00 per million events

```
Monthly events: 1,296,000,000
Cost: 1,296 × $1.00 = $1,296.00/month
```

**Optimizations:**
- Use event filtering to reduce Lambda invocations (-40% potential savings)
- Archive only critical events (vs. all events)

**Optimized cost:** $1,296/month (no reduction possible for ingestion)

---

#### 2. AWS Lambda

**Pricing:**
- Requests: $0.20 per million requests
- Duration: $0.0000166667 per GB-second

**Configuration:**
- Memory: 512 MB (0.5 GB)
- Average duration: 50ms (0.05 sec)
- Provisioned concurrency: 100 instances

**Calculations:**

```
# Request charges
Invocations: 1,296,000,000
Request cost: 1,296 × $0.20 = $259.20

# Compute charges (on-demand)
GB-seconds: 1,296,000,000 × 0.5 GB × 0.05 sec = 32,400,000 GB-sec
Compute cost: 32,400,000 × $0.0000166667 = $540.00

# Provisioned concurrency charges
PC instances: 100
PC GB-hours: 100 × 0.5 GB × 730 hours = 36,500 GB-hr
PC cost: 36,500 × $0.000009722 = $354.85

# Free tier (first 1M requests, 400,000 GB-sec)
Free tier savings: -$0.20 (requests) - $6.67 (compute) = -$6.87

Total Lambda cost: $259.20 + $540.00 + $354.85 - $6.87 = $1,147.18/month
```

**Optimizations:**
- Reduce provisioned concurrency to 50 instances (-$177/month)
- Optimize code to reduce duration by 20% (-$108/month)
- Use Lambda reserved concurrency only (no provisioned) (-$355/month, but +50ms P95 latency)

**Optimized cost:** $792/month (reduced provisioned concurrency)

---

#### 3. Amazon DynamoDB

**On-Demand Pricing:**
- Write Request Units (WRU): $1.25 per million writes
- Read Request Units (RRU): $0.25 per million reads

**Configuration:**
- Billing mode: On-demand
- Item size: 2 KB average
- Writes: 1.296 billion/month
- Reads: 100 million/month (for dashboards, analytics)

**Calculations:**

```
# Write costs
WRUs needed: 1,296,000,000 writes
Write cost: 1,296 × $1.25 = $1,620.00

# Read costs (eventual consistency)
RRUs needed: 100,000,000 reads ÷ 2 = 50 million RRUs
Read cost: 50 × $0.25 = $12.50

# Storage costs
Storage: 500 GB (after 1 month, with TTL cleanup)
Storage cost: 500 GB × $0.25 = $125.00

# Backup costs (point-in-time recovery)
Backup storage: 500 GB
Backup cost: 500 GB × $0.20 = $100.00

Total DynamoDB cost: $1,620.00 + $12.50 + $125.00 + $100.00 = $1,857.50/month
```

**Optimizations (Provisioned Mode):**

```
# Provisioned capacity (if traffic predictable)
Write Capacity Units (WCU): 500 (for 500 writes/sec)
Read Capacity Units (RCU): 100 (for ~100 reads/sec)

WCU cost: 500 × $0.00065/hr × 730 hrs = $237.25
RCU cost: 100 × $0.00013/hr × 730 hrs = $94.90

# Auto-scaling during peak (2,000 events/sec for 6 hours/day)
Peak WCU: 2,000
Peak duration: 6 hrs/day × 30 days = 180 hrs
Peak WCU cost: 1,500 (delta) × $0.00065/hr × 180 hrs = $175.50

# Storage (same)
Storage + Backup: $225.00

Total DynamoDB cost (provisioned): $237.25 + $94.90 + $175.50 + $225.00 = $732.65/month
```

**Savings with provisioned mode:** $1,125/month (60% reduction)

**Recommendation:** Start on-demand, switch to provisioned after 3 months when traffic patterns known.

---

#### 4. Amazon CloudWatch

**Pricing:**
- Logs ingestion: $0.50 per GB
- Logs storage: $0.03 per GB/month
- Custom metrics: $0.30 per metric/month
- Dashboard: $3.00 per dashboard/month
- Alarms: $0.10 per alarm/month

**Configuration:**
- Log ingestion: 50 GB/month (1,296M invocations × 40 KB avg log)
- Log retention: 30 days
- Custom metrics: 20 metrics
- Dashboards: 2
- Alarms: 15

**Calculations:**

```
Logs ingestion: 50 GB × $0.50 = $25.00
Logs storage: 50 GB × $0.03 = $1.50
Metrics: 20 × $0.30 = $6.00
Dashboards: 2 × $3.00 = $6.00
Alarms: 15 × $0.10 = $1.50

Total CloudWatch cost: $40.00/month
```

**Optimizations:**
- Reduce log retention to 7 days (-$1.13/month)
- Sample logs at 10% for non-errors (-$22.50/month)
- Use CloudWatch Logs Insights instead of exported logs

**Optimized cost:** $17.50/month

---

#### 5. AWS X-Ray

**Pricing:**
- Traces recorded: $5.00 per million traces
- Traces retrieved: $0.50 per million traces

**Configuration:**
- Sampling: 10% of requests
- Traces recorded: 129.6 million/month
- Traces retrieved: 1 million/month (for debugging)

**Calculations:**

```
Traces recorded: 129.6 × $5.00 = $648.00
Traces retrieved: 1 × $0.50 = $0.50

Total X-Ray cost: $648.50/month
```

**Optimizations:**
- Reduce sampling to 5% (-$324/month)
- Sample only errors and slow requests (-$550/month)

**Optimized cost:** $98/month (5% sampling)

---

#### 6. Amazon SQS (Dead Letter Queues)

**Pricing:** $0.40 per million requests

**Configuration:**
- DLQ messages: 1,000/month (0.0001% error rate)
- DLQ retrieval: 1,000/month

**Calculations:**

```
DLQ messages: 0.000001 million × $0.40 = $0.0004
DLQ retrieval: 0.000001 million × $0.40 = $0.0004

Total SQS cost: $0.001/month (negligible)
```

---

#### 7. AWS KMS

**Pricing:**
- Customer managed key: $1.00 per key/month
- Requests: $0.03 per 10,000 requests

**Configuration:**
- CMK: 1 key
- Encryption requests: 1.296 billion/month

**Calculations:**

```
CMK cost: 1 × $1.00 = $1.00
Requests: 1,296,000,000 ÷ 10,000 × $0.03 = $3,888.00

Total KMS cost: $3,889.00/month
```

**Optimizations:**
- Use AWS-managed keys (free, but less control)
- Cache decrypted secrets in Lambda global scope (-99% requests)

**Optimized cost:** $40/month (with caching)

---

#### 8. Amazon S3 (Archive)

**Pricing:**
- Standard storage: $0.023 per GB/month
- PUT requests: $0.005 per 1,000 requests

**Configuration:**
- Archive via Kinesis Firehose: 1.296 billion events/month
- Storage: 2.5 TB/month (2 KB × 1.296B events)
- Retention: 7 years with lifecycle policies

**Calculations:**

```
# Month 1
Storage (Standard): 2,500 GB × $0.023 = $57.50
PUT requests: 1,296,000,000 ÷ 1,000 × $0.005 = $6,480.00

# After 90 days (Standard-IA)
Standard-IA storage: 2,500 GB × $0.0125 = $31.25

# After 1 year (Glacier)
Glacier storage: 30,000 GB × $0.004 = $120.00

# After 3 years (Deep Archive)
Deep Archive: 90,000 GB × $0.00099 = $89.10

Total S3 cost (month 1): $57.50 + $6,480.00 = $6,537.50/month
```

**Optimizations:**
- Use S3 Intelligent-Tiering (auto-moves to cheaper tiers)
- Batch events before writing (reduce PUT requests by 90%)
- Compress events with gzip (reduce storage by 60%)

**Optimized cost:** $150/month (batching + compression + lifecycle)

---

### Total Monthly Cost Summary

| Service | Base Cost | Optimized Cost | Optimization |
|---------|-----------|----------------|--------------|
| EventBridge | $1,296 | $1,296 | None (ingestion required) |
| Lambda | $1,147 | $792 | Reduce provisioned concurrency |
| DynamoDB | $1,858 | $733 | Switch to provisioned mode |
| CloudWatch | $40 | $18 | Reduce log retention, sampling |
| X-Ray | $649 | $98 | 5% sampling vs. 10% |
| SQS (DLQ) | < $1 | < $1 | N/A |
| KMS | $3,889 | $40 | Cache secrets in Lambda |
| S3 Archive | $6,538 | $150 | Batching, compression, lifecycle |
| **Total** | **$15,417** | **$3,127** | **80% reduction** |

---

## Cost Optimization Strategies

### Phase 1: Quick Wins (Week 1)

1. **Cache KMS secrets in Lambda global scope**
   - Savings: $3,850/month
   - Effort: 2 hours
   - Risk: Low

2. **Batch S3 writes (Kinesis Firehose buffer)**
   - Savings: $6,000/month
   - Effort: 4 hours
   - Risk: Low

3. **Reduce X-Ray sampling to 5%**
   - Savings: $550/month
   - Effort: 1 hour
   - Risk: Low (still captures errors)

**Total Phase 1 savings:** $10,400/month

---

### Phase 2: Traffic Analysis (Month 2-3)

4. **Switch DynamoDB to provisioned mode**
   - Savings: $1,125/month
   - Effort: 8 hours (capacity planning)
   - Risk: Medium (requires traffic analysis)

5. **Optimize Lambda duration (code optimization)**
   - Savings: $108/month
   - Effort: 16 hours
   - Risk: Low

6. **Reduce Lambda provisioned concurrency**
   - Savings: $177/month
   - Effort: 4 hours
   - Risk: Medium (monitor P95 latency)

**Total Phase 2 savings:** $1,410/month

---

### Phase 3: Advanced Optimizations (Month 4+)

7. **Implement DynamoDB DAX caching**
   - Savings: $500/month (reduce read capacity)
   - Cost: $200/month (DAX cluster)
   - Net savings: $300/month

8. **Use S3 Intelligent-Tiering**
   - Savings: $50/month
   - Effort: 2 hours
   - Risk: None

9. **Implement CloudWatch Logs sampling (non-errors)**
   - Savings: $22/month
   - Effort: 4 hours
   - Risk: Low

**Total Phase 3 savings:** $372/month

---

## Capacity Planning

### Current Capacity (500 events/sec)

| Service | Current | Headroom | Limit |
|---------|---------|----------|-------|
| EventBridge | 500/sec | 95% | 10,000/sec (soft limit) |
| Lambda concurrency | 125 | 75% | 500 (reserved) |
| DynamoDB WCU | 500 | Auto | 40,000 (soft limit) |
| DynamoDB RRU | 100 | Auto | 40,000 (soft limit) |

### Scaling Thresholds

**Trigger auto-scaling when:**

```yaml
Scaling Triggers:
  Lambda:
    Metric: ProvisionedConcurrencyUtilization
    Threshold: 70%
    Action: Increase by 50 instances

  DynamoDB:
    Metric: ConsumedWriteCapacityUnits
    Threshold: 70% of provisioned
    Action: Increase WCU by 50%

  EventBridge:
    Metric: ThrottledRules
    Threshold: > 0
    Action: Request limit increase
```

### Projected Growth (6 months)

| Month | Events/sec | Lambda Cost | DynamoDB Cost | Total Cost |
|-------|-----------|-------------|---------------|------------|
| 1 | 500 | $792 | $733 | $3,127 |
| 2 | 750 | $1,188 | $1,100 | $4,690 |
| 3 | 1,000 | $1,584 | $1,466 | $6,253 |
| 4 | 1,500 | $2,376 | $2,199 | $9,378 |
| 5 | 2,000 | $3,168 | $2,932 | $12,503 |
| 6 | 2,500 | $3,960 | $3,665 | $15,628 |

---

## Cost Monitoring & Alerts

### CloudWatch Billing Alarms

```yaml
BillingAlarms:
  - Name: MonthlyCostThreshold
    Metric: EstimatedCharges
    Threshold: $4,000
    Period: 1 day
    Statistic: Maximum
    Actions:
      - SNS: arn:aws:sns:us-east-1:123456789012:billing-alerts

  - Name: DailySpike
    Metric: EstimatedCharges
    Threshold: $200
    Period: 1 hour
    Statistic: Maximum
    Actions:
      - SNS: arn:aws:sns:us-east-1:123456789012:billing-alerts

  - Name: DynamoDBCostAnomaly
    Metric: EstimatedCharges
    Dimensions:
      ServiceName: AmazonDynamoDB
    Threshold: $100
    Period: 1 day
    Actions:
      - SNS: arn:aws:sns:us-east-1:123456789012:billing-alerts
```

### AWS Cost Explorer Tags

```yaml
CostAllocationTags:
  - Environment: production
  - Project: ServerlessDataPipeline
  - CostCenter: DataPlatform
  - Owner: data-platform-team
  - BillingGroup: Engineering
```

---

## ROI Analysis

### Cost Comparison: Serverless vs. EC2-based

| Approach | Setup Cost | Monthly Cost (500 events/sec) | Maintenance Hours/Month |
|----------|------------|-------------------------------|------------------------|
| **Serverless (proposed)** | $0 | $3,127 | 4 hours |
| **EC2 (t3.xlarge × 3)** | $2,000 | $450 (compute) + $1,500 (RDS) = $1,950 | 40 hours |
| **Managed Kafka + RDS** | $5,000 | $3,500 | 60 hours |

**Winner:** Serverless ✅ (lower operational burden, auto-scaling)

---

**Next Steps:**
- [Operational Runbook →](09-operational-runbook.md)
- [Cost Optimization Scripts →](../scripts/cost-analysis.py)
