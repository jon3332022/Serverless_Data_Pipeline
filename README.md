# Serverless Data Pipeline - Production Architecture

> **Enterprise-grade, event-driven data pipeline on AWS**  
> Designed for 99.99% uptime, 500-5,000 events/sec, SOC2/ISO27001 compliance

## 📋 Project Overview

This repository contains a complete production-ready design and implementation for a serverless data pipeline on AWS, featuring:

- **Event-driven architecture** using EventBridge, Lambda, and DynamoDB
- **High availability** across multiple AZs with resilience to partial failures
- **Production observability** with CloudWatch, X-Ray, and structured logging
- **Security-first design** with least-privilege IAM, encryption, and audit trails
- **Cost-optimized** with predictable SLOs and autoscaling

## 🏗️ Repository Structure

```
.
├── docs/
│   ├── 01-architecture.md          # High-level architecture & diagrams
│   ├── 02-component-design.md      # Detailed component specifications
│   ├── 03-non-functional-requirements.md
│   ├── 04-security-compliance.md   # IAM, encryption, VPC, auditing
│   ├── 05-observability-sre.md     # Metrics, logging, tracing, runbooks
│   ├── 06-testing-strategy.md      # Unit, integration, chaos testing
│   ├── 07-cicd-deployment.md       # Pipeline, IaC, canary deploys
│   ├── 08-cost-capacity.md         # Cost estimation & optimization
│   ├── 09-operational-runbook.md   # Demo scripts, procedures
│   └── 10-appendix.md              # Trade-offs, alternatives, roadmap
├── infrastructure/
│   ├── cdk/                        # AWS CDK (TypeScript)
│   │   ├── lib/
│   │   │   ├── event-pipeline-stack.ts
│   │   │   ├── dynamodb-stack.ts
│   │   │   └── monitoring-stack.ts
│   │   ├── bin/app.ts
│   │   ├── package.json
│   │   └── cdk.json
│   └── schemas/                    # Event schemas (JSON Schema)
│       ├── data-ingestion-v1.json
│       └── schema-registry.json
├── src/
│   ├── handlers/
│   │   ├── ingest/                 # Event ingestion Lambda
│   │   │   ├── handler.py
│   │   │   ├── idempotency.py
│   │   │   ├── validator.py
│   │   │   └── requirements.txt
│   │   ├── transform/              # Data transformation Lambda
│   │   │   └── handler.py
│   │   └── enrich/                 # Data enrichment Lambda
│   │       └── handler.py
│   ├── shared/
│   │   ├── logger.py               # Structured logging
│   │   ├── metrics.py              # Custom metrics
│   │   ├── tracer.py               # X-Ray tracing
│   │   └── models.py               # Data models
│   └── layers/
│       └── common/                 # Lambda layer dependencies
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── load/
│       └── artillery-scenarios.yml
├── .github/
│   └── workflows/
│       ├── ci.yml
│       ├── deploy-dev.yml
│       ├── deploy-prod.yml
│       └── canary-deployment.yml
├── scripts/
│   ├── deploy.sh
│   ├── rollback.sh
│   ├── inject-events.py            # Demo event generator
│   └── chaos-test.sh
└── config/
    ├── dev.yml
    ├── staging.yml
    └── prod.yml
```

## 🚀 Quick Start

### Prerequisites
- AWS Account with appropriate permissions
- AWS CLI v2 configured
- Node.js 18+ and Python 3.11+
- AWS CDK v2 installed (`npm install -g aws-cdk`)

### Deploy to Dev Environment

```bash
# Install dependencies
cd infrastructure/cdk
npm install

# Bootstrap CDK (first time only)
cdk bootstrap aws://ACCOUNT-ID/us-east-1

# Deploy infrastructure
cdk deploy --all --context env=dev

# Deploy Lambda functions
cd ../../src/handlers/ingest
pip install -r requirements.txt -t ./package
cd package && zip -r ../function.zip . && cd ..
zip -g function.zip handler.py

# Run demo
python scripts/inject-events.py --rate 100 --duration 60
```

## 📊 Key Metrics & SLOs

| Metric | Target | P95 | P99 |
|--------|--------|-----|-----|
| Event Ingestion Latency | < 100ms | < 150ms | < 300ms |
| End-to-end Processing | < 500ms | < 800ms | < 1.5s |
| Availability | 99.99% | - | - |
| Error Rate | < 0.1% | - | - |
| Throughput | 500 events/sec sustained | 2,000 events/sec | 5,000 events/sec |

## 🛡️ Security Features

- ✅ Least-privilege IAM with resource-based policies
- ✅ Encryption at rest (DynamoDB, CloudWatch Logs)
- ✅ Encryption in transit (TLS 1.2+)
- ✅ VPC endpoints for private connectivity
- ✅ AWS Secrets Manager integration
- ✅ CloudTrail audit logging
- ✅ SOC2 / ISO27001 compliant controls

## 📈 Cost Estimation

**Expected monthly cost (500 events/sec sustained):**

| Service | Volume | Monthly Cost |
|---------|--------|--------------|
| Lambda | ~1.3B invocations | $260 |
| DynamoDB | 500 WCU, 100 RCU (on-demand) | $350 |
| EventBridge | 1.3B events | $130 |
| CloudWatch | Logs + Metrics | $80 |
| X-Ray | 10% sampling | $25 |
| **Total** | | **~$845/month** |

See [docs/08-cost-capacity.md](docs/08-cost-capacity.md) for detailed breakdown.

## 📚 Documentation

1. [**Architecture Overview**](docs/01-architecture.md) - System design, components, data flow
2. [**Component Design**](docs/02-component-design.md) - Event schemas, Lambda patterns, DynamoDB design
3. [**Non-Functional Requirements**](docs/03-non-functional-requirements.md) - SLOs, availability, durability
4. [**Security & Compliance**](docs/04-security-compliance.md) - IAM policies, encryption, auditing
5. [**Observability & SRE**](docs/05-observability-sre.md) - Metrics, dashboards, runbooks
6. [**Testing Strategy**](docs/06-testing-strategy.md) - Unit, integration, chaos testing
7. [**CI/CD & Deployment**](docs/07-cicd-deployment.md) - Pipeline, canary deploys, rollback
8. [**Cost & Capacity**](docs/08-cost-capacity.md) - Cost optimization, autoscaling
9. [**Operational Runbook**](docs/09-operational-runbook.md) - Demo, incidents, procedures
10. [**Appendix**](docs/10-appendix.md) - Trade-offs, alternatives, MVP roadmap

## 🎯 MVP Implementation Roadmap

### Week 1: Foundation
- [x] Core infrastructure (EventBridge, Lambda, DynamoDB)
- [x] Basic event ingestion handler with idempotency
- [x] CloudWatch logging and basic metrics
- [x] CI/CD pipeline setup

### Week 2: Resilience & Observability
- [x] DLQ and error handling
- [x] X-Ray tracing integration
- [x] CloudWatch dashboards and alarms
- [x] Integration tests

### Month 1: Production Readiness
- [x] Security hardening (IAM, encryption, VPC)
- [x] Load testing and performance tuning
- [x] Canary deployment pipeline
- [x] Operational runbooks
- [x] Cost optimization review

See [docs/10-appendix.md](docs/10-appendix.md) for complete roadmap.

## 🔧 Operations

### Common Tasks

```bash
# View logs
aws logs tail /aws/lambda/data-pipeline-ingest --follow

# Check metrics
aws cloudwatch get-metric-statistics \
  --namespace DataPipeline \
  --metric-name EventsProcessed \
  --start-time 2025-10-05T00:00:00Z \
  --end-time 2025-10-05T23:59:59Z \
  --period 300 \
  --statistics Sum

# Trigger canary deployment
gh workflow run canary-deployment.yml

# Emergency rollback
./scripts/rollback.sh --version v1.2.3
```

### Incident Response

See [docs/09-operational-runbook.md](docs/09-operational-runbook.md) for detailed runbooks:
- Lambda throttling
- DynamoDB hot partitions
- Duplicate event handling
- EventBridge rule failures

## 🤝 Contributing

1. Create feature branch from `main`
2. Make changes with tests
3. Run `npm run test && npm run lint`
4. Submit PR with description
5. CI/CD will validate and deploy to dev

## 📄 License
creator - Jonatha Reyes

## 🆘 Support

- Documentation: [docs/](docs/)
- Issues: GitHub Issues
- Internal: #data-platform-support Slack channel
