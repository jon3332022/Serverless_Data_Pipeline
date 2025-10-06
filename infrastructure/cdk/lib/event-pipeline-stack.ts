import * as cdk from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import { Construct } from 'constructs';

interface EventPipelineStackProps extends cdk.StackProps {
  table: dynamodb.Table;
  idempotencyTable: dynamodb.Table;
}

export class EventPipelineStack extends cdk.Stack {
  public readonly eventBus: events.EventBus;
  public readonly ingestFunction: lambda.Function;

  constructor(scope: Construct, id: string, props: EventPipelineStackProps) {
    super(scope, id, props);

    // EventBridge Custom Event Bus
    this.eventBus = new events.EventBus(this, 'DataPipelineEventBus', {
      eventBusName: 'data-pipeline-event-bus',
    });

    // EventBridge Archive (14-day retention for disaster recovery)
    new events.Archive(this, 'EventBusArchive', {
      archiveName: 'data-pipeline-archive',
      eventPattern: {
        source: events.Match.prefix(''),
      },
      sourceEventBus: this.eventBus,
      retention: cdk.Duration.days(14),
      description: '14-day archive for event replay and disaster recovery',
    });

    // Dead Letter Queue for failed Lambda invocations
    const dlq = new sqs.Queue(this, 'IngestDLQ', {
      queueName: 'data-pipeline-ingest-dlq',
      retentionPeriod: cdk.Duration.days(14),
      encryption: sqs.QueueEncryption.KMS_MANAGED,
    });

    // Lambda Layer for shared dependencies
    const powertoolsLayer = lambda.LayerVersion.fromLayerVersionArn(
      this,
      'PowertoolsLayer',
      `arn:aws:lambda:${this.region}:017000801446:layer:AWSLambdaPowertoolsPythonV2:59`
    );

    // Lambda Execution Role
    const lambdaRole = new iam.Role(this, 'IngestLambdaRole', {
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
      description: 'Execution role for data pipeline ingest Lambda',
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSLambdaBasicExecutionRole'),
        iam.ManagedPolicy.fromAwsManagedPolicyName('AWSXRayDaemonWriteAccess'),
      ],
    });

    // Grant DynamoDB permissions
    props.table.grantReadWriteData(lambdaRole);
    props.idempotencyTable.grantReadWriteData(lambdaRole);

    // Grant EventBridge PutEvents permission
    lambdaRole.addToPolicy(new iam.PolicyStatement({
      actions: ['events:PutEvents'],
      resources: [this.eventBus.eventBusArn],
    }));

    // Grant SQS DLQ permissions
    dlq.grantSendMessages(lambdaRole);

    // Ingest Lambda Function
    this.ingestFunction = new lambda.Function(this, 'IngestFunction', {
      functionName: 'data-pipeline-ingest',
      runtime: lambda.Runtime.PYTHON_3_11,
      handler: 'handler.lambda_handler',
      code: lambda.Code.fromAsset('../../../src/handlers/ingest'),
      memorySize: 512,
      timeout: cdk.Duration.seconds(30),
      role: lambdaRole,
      layers: [powertoolsLayer],
      reservedConcurrentExecutions: 500,
      environment: {
        TABLE_NAME: props.table.tableName,
        IDEMPOTENCY_TABLE_NAME: props.idempotencyTable.tableName,
        EVENT_BUS_NAME: this.eventBus.eventBusName,
        POWERTOOLS_SERVICE_NAME: 'data-pipeline-ingest',
        POWERTOOLS_METRICS_NAMESPACE: 'DataPipeline',
        LOG_LEVEL: 'INFO',
      },
      deadLetterQueue: dlq,
      tracing: lambda.Tracing.ACTIVE,
      description: 'Ingest events from EventBridge and write to DynamoDB',
    });

    // Provisioned concurrency for P95 latency
    const alias = this.ingestFunction.addAlias('live', {
      provisionedConcurrentExecutions: 100,
      description: 'Production alias with provisioned concurrency',
    });

    // EventBridge Rule: Route all data events to ingest Lambda
    const ingestRule = new events.Rule(this, 'IngestRule', {
      ruleName: 'route-to-ingest-lambda',
      eventBus: this.eventBus,
      description: 'Route all data.* events to ingestion Lambda',
      eventPattern: {
        source: ['api-gateway', 'iot-core', 's3-upload', 'batch-import'],
        detailType: ['data.created', 'data.updated', 'data.deleted'],
      },
    });

    ingestRule.addTarget(
      new targets.LambdaFunction(alias, {
        deadLetterQueue: dlq,
        maxEventAge: cdk.Duration.hours(1),
        retryAttempts: 3,
      })
    );

    // Outputs
    new cdk.CfnOutput(this, 'EventBusName', {
      value: this.eventBus.eventBusName,
      description: 'EventBridge custom event bus name',
    });

    new cdk.CfnOutput(this, 'IngestFunctionArn', {
      value: this.ingestFunction.functionArn,
      description: 'Ingest Lambda function ARN',
    });

    new cdk.CfnOutput(this, 'DLQUrl', {
      value: dlq.queueUrl,
      description: 'Dead letter queue URL',
    });
  }
}
