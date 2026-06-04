# SPLK CSV Processor

This repo contains a small CSV upload service and the Kubernetes/IaC bits around it for the SPLK case study.

The application lets a user upload a CSV file, renders the parsed rows back in the browser, keeps a list of previously uploaded files, and stores processed files in object storage. Locally that object storage is MinIO. In AWS it is S3, with a lifecycle rule that moves uploaded files to Glacier after 30 days.

There are two deployment paths in here:

- Minikube for local testing
- kops for the AWS cluster configuration

The kops cluster is not expected to be running for the case study, but the config is included so the AWS shape is clear.

## Layout

```text
app/                  Flask app and Dockerfile
helm/                 Helm chart for the app workload
kops/                 kops cluster and instance group manifests
ansible/              Local and AWS playbooks
soh-1-.csv            Sample CSV file
```

## Prerequisites

Common tools:

- Docker
- Python 3
- Ansible
- Helm
- kubectl

For local runs:

- Minikube

For AWS/kops work:

- kops
- AWS CLI

Install the Ansible collections used by the playbooks:

```bash
ansible-galaxy collection install kubernetes.core amazon.aws community.aws
```

Before running the AWS playbook, make sure AWS credentials are available on the workstation. Any normal AWS auth method is fine: `aws configure`, SSO, environment variables, or a named profile if that is how the machine is set up.

The AWS identity needs enough access to manage S3 buckets/lifecycle rules, read and write the kops state bucket, and create the usual kops resources in EC2, IAM, VPC, and Auto Scaling.

## Application

The app is a simple Flask service using `boto3` for object storage.

It stores uploaded CSVs under:

```text
files/
```

For Minikube, the chart sets:

```text
S3_ENDPOINT=http://minio:9000
S3_BUCKET=csv-files
```

For AWS, `S3_ENDPOINT` is not set. That makes boto3 use the normal AWS S3 endpoint for the configured region.

## Kubernetes Workload

The Helm chart deploys the Flask app and nginx in the same pod:

```text
Pod
├── app
│   └── Flask application
└── nginx
    ├── serves static files
    └── proxies requests to Flask
```

The static files are copied into an `emptyDir` volume and shared with nginx. No NFS is used.

The chart also creates the Service, ConfigMap, HPA, and CPU/memory requests for the containers. The service is currently a `NodePort`, which is fine for the case study and local testing. For a production AWS setup I would put an ingress controller or AWS load balancer in front of the app instead of exposing it directly through a node port.

The base Helm values are in:

```text
helm/values.yaml
```

Environment-specific overrides are split out:

```text
helm/values-minikube.yaml
helm/values-aws.yaml
```

## Local Run

The Minikube playbook starts Minikube, deploys MinIO, creates the local bucket, and installs the chart with the Minikube values file.

```bash
ansible-playbook ansible/minikube.yml
```

Get the app URL:

```bash
minikube service csv-processor --url
```

## AWS / kops Run

The AWS playbook creates the upload bucket, applies the Glacier lifecycle rule, loads the kops cluster/instance group manifests, and deploys the chart with the AWS values file.

```bash
ansible-playbook ansible/kops.yml
```

The playbook sets `KOPS_STATE_STORE` for the kops commands from `ansible/kops-vars.yml`, so it does not need to be exported separately.

The kops config includes:

- one control-plane instance group
- one on-demand worker instance group
- one spot worker instance group
- mixed instance types for the spot workers
- cluster autoscaler enabled at cluster level

Instance groups:

```text
control-plane      t3.medium     min=1 max=1
nodes-ondemand     t3.medium     min=1 max=3 lifecycle=ondemand
nodes-spot         t3/t3a.medium min=0 max=3 lifecycle=spot
```

## S3 Lifecycle

The AWS playbook applies this lifecycle rule to the upload bucket:

```yaml
rule_id: move-csv-files-to-glacier
prefix: files/
transition_days: 30
storage_class: glacier
status: enabled
```

That is the same bucket used by `helm/values-aws.yaml`.

## Architecture

```text
Browser
  |
  v
Kubernetes Service
  |
  v
nginx container
  |
  v
Flask app
  |
  v
Object storage

Local: MinIO
AWS:   S3 bucket with Glacier lifecycle rule
```

The diagram files are kept in:

```text
architecture/
```

Screenshots from the local Minikube run are kept in:

```text
screenshots/
```

## Useful Commands

Render the local manifests:

```bash
helm template csv-processor ./helm \
  -f helm/values.yaml \
  -f helm/values-minikube.yaml
```

Render the AWS manifests:

```bash
helm template csv-processor ./helm \
  -f helm/values.yaml \
  -f helm/values-aws.yaml
```

Lint both chart paths:

```bash
helm lint ./helm -f helm/values.yaml -f helm/values-minikube.yaml
helm lint ./helm -f helm/values.yaml -f helm/values-aws.yaml
```

Check the playbooks:

```bash
ansible-playbook --syntax-check ansible/minikube.yml
ansible-playbook --syntax-check ansible/kops.yml
```
