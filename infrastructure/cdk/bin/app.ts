#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { EventPipelineStack } from '../lib/event-pipeline-stack';
import { DynamoDBStack } from '../lib/dynamodb-stack';
import { MonitoringStack } from '../lib/monitoring-stack';

const app = new cdk.App();

const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION || 'us-east-1',
};

const environmentName = app.node.tryGetContext('env') || 'dev';

// Tags applied to all resources
const defaultTags = {
  Environment: environmentName,
  Project: 'ServerlessDataPipeline',
  ManagedBy: 'CDK',
  CostCenter: 'DataPlatform',
};

// DynamoDB Stack (data layer)
const dynamoDBStack = new DynamoDBStack(app, `DataPipelineDynamoDBStack-${environmentName}`, {
  env,
  stackName: `data-pipeline-dynamodb-${environmentName}`,
  description: 'DynamoDB tables for serverless data pipeline',
  tags: defaultTags,
});

// Event Pipeline Stack (processing layer)
const pipelineStack = new EventPipelineStack(app, `DataPipelineStack-${environmentName}`, {
  env,
  stackName: `data-pipeline-${environmentName}`,
  description: 'EventBridge and Lambda functions for serverless data pipeline',
  tags: defaultTags,
  table: dynamoDBStack.table,
  idempotencyTable: dynamoDBStack.idempotencyTable,
});

// Monitoring Stack (observability layer)
const monitoringStack = new MonitoringStack(app, `DataPipelineMonitoringStack-${environmentName}`, {
  env,
  stackName: `data-pipeline-monitoring-${environmentName}`,
  description: 'CloudWatch dashboards and alarms for serverless data pipeline',
  tags: defaultTags,
  ingestFunction: pipelineStack.ingestFunction,
  table: dynamoDBStack.table,
});

// Stack dependencies
pipelineStack.addDependency(dynamoDBStack);
monitoringStack.addDependency(pipelineStack);

app.synth();
