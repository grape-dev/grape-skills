---
name: huawei-iam
description: "Use when managing IAM users, groups, roles, policies, agencies, projects, or access keys on Huawei Cloud. Covers IAM policy structure, least-privilege design, temporary credentials (STS), OneAccess integration, and security best practices. Triggers on: IAM, permission, policy, role, user, group, AK/SK, access key, agency, project, authorization. NOT for: DEW secret management (use huawei-dew)."
version: 1
---

# Huawei Cloud IAM

**STOP - Do not answer from general knowledge.** Follow the procedure below.

Always run `hcloud <Service> <Operation> --help` before constructing commands to discover exact parameter names and requirements.

## Overview

Domain expertise for Huawei Cloud Identity and Access Management (IAM). Covers user/group/role lifecycle, policy design, temporary credentials, and security best practices.

## Critical Warnings

| Trap | Why |
|------|-----|
| NEVER create IAM users for humans | Use OneAccess (IAM Identity Center) or federated SSO |
| NEVER create long-term AK/SK | Use temporary STS tokens via agencies |
| Wildcard policies dangerous | Effect:Allow + Resource:* = full access. Always scope resources |
| Agency trust is powerful | Agencies let services assume roles. Always add conditions |
| Root account must have MFA | Root AK/SK is all-powerful. Enable MFA immediately |

## Policy Structure

`json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["ecs:*"],
    "Resource": ["*"],
    "Condition": {
      "StringEquals": {"g:SourceVpc": "vpc-xxx"}
    }
  }]
}
`

## Common Workflows

| Task | Command | Steps |
|------|---------|-------|
| List users | hcloud IAM ListUsers | references/iam-ops.md |
| Create group | hcloud IAM CreateGroup --group.name=<name> | references/iam-ops.md |
| Create custom policy | hcloud IAM CreateCustomPolicy --policy.name=<n> --policy.document=<json> | See Policy Examples below |
| Create agency | hcloud IAM CreateAgency --agency.name=<n> --agency.domain_id=<id> --agency.trust_policy=<json> | references/agency.md |
| Get temporary credential | hcloud STS GetTemporaryCredential --agency_name=<n> --domain_id=<id> --duration_seconds=3600 | references/sts.md |
| Attach policy | hcloud IAM AttachGroupPolicy --group_id=<id> --policy_id=<id> | references/iam-ops.md |

## Policy Examples (Least Privilege)

| Role | Actions | Resource |
|------|---------|----------|
| ECS Reader | ecs:List*, ecs:Get*, ecs:Describe* | * |
| OBS Bucket Operator | obs:Get*, obs:Put*, obs:Delete*, obs:List* | obs:*:*:bucket:my-bucket |
| RDS Backup Operator | rds:CreateBackup, rds:RestoreFromBackup, rds:ListBackup | rds:* |

> See "IAM Policy Examples" section below for complete policy JSON templates with conditions.

## Troubleshooting

| Error | Root Cause -> Fix |
|-------|------------------|
| AccessDenied | Missing IAM permission -> Check policy action and resource scope |
| AuthFailure | Expired AK/SK or wrong project -> Renew credentials / Check project ID |
| Agency trust failed | Missing trust policy condition -> Add g:SourceAccount condition |
| Quota exceeded | IAM user/group/policy limit -> Request quota increase |

## Security Considerations

- MUST NOT create IAM users. Use OneAccess or federated SSO
- MUST NOT create long-term AK/SK. Use STS temporary tokens
- MUST scope Resource ARNs. Never use wildcard *
- MUST add conditions to trust policies (g:SourceAccount, g:SourceUrn)
- SHOULD rotate credentials every 90 days

## Agencies (Cross-Service Delegation)

Agencies allow one service to act on behalf of another. Common use cases:

### FunctionGraph Agency (VPC Access)

FunctionGraph needs an agency to access VPC resources (RDS, DCS, etc.):

```bash
# 1. Create agency with FunctionGraph trust
hcloud IAM CreateAgency --agency_name=<name> --trust_domain_name=functiongraph

# 2. Attach VPC Administrator role
hcloud IAM GrantRoleToAgency --agency_name=<name> --role_id=<role-id>

# 3. Use in CreateFunction
hcloud FunctionGraph CreateFunction ... --app_xrole=<agency-name>
```

Common roles for FunctionGraph: VPC Administrator, RDS Administrator, DCS Administrator.

## MCP Tools

- huaweicloud_list_operations service=IAM
- huaweicloud_run_readonly_command for user/policy discovery

## References

- IAM Docs: https://support.huaweicloud.com/iam/
- IAM Action Reference: https://support.huaweicloud.com/usermanual-iam/iam_01_0001.html
- Policy Syntax: https://support.huaweicloud.com/usermanual-iam/iam_01_0602.html

---

## IAM Quick Reference

## Common Operations

```bash
hcloud IAM KeystoneListProjects                  # list projects
hcloud IAM KeystoneListUsers                     # list users
hcloud IAM KeystoneListGroups                    # list groups
hcloud IAM ListCustomPolicies                    # list custom policies
hcloud IAM ListAgencies                          # list agencies
hcloud IAM KeystoneListAuthDomains               # list domains
hcloud IAM KeystoneShowUser                      # show user detail
```

## Credential Management

```bash
hcloud IAM KeystoneListAccessKeys --user_id=<id> # list AK/SK for user
hcloud IAM CreateLoginToken                      # create login token
hcloud IAM GetAccountSummary                     # account summary
```

## Security Best Practices

1. **NEVER create IAM users** — use IAM Identity Center or temporary STS tokens
2. **NEVER create long-term AK/SK** — use temporary credentials
3. **Least privilege by default** — start empty, add only needed actions
4. **Scope resources** — no `*` wildcards on Resource
5. **Use condition keys** — `g:RequestedRegion`, `g:ResourceTag`, `g:CurrentTime`
6. **Rotate AK/SK every 90 days** — or use agency delegation

## IAM vs AWS Comparison

| AWS | Huawei Cloud |
|-----|-------------|
| `iam:ListUsers` | `iam:users:list` (lowercase + colon) |
| AWS Managed Policy | System Policy (系统策略) |
| Customer Managed | Custom Policy (自定义策略) |
| Resource-Based Policy | Project-Level Policy (项目级策略) |
| IAM Role | Agency (委托) |

> Huawei Cloud IAM action naming: `<service>:<resource>:<action>`. Always verify at https://support.huaweicloud.com/usermanual-iam/iam_01_0001.html

## Confused Deputy Protection

```json
{
  "Effect": "Allow",
  "Action": ["ecs:*"],
  "Resource": ["*"],
  "Condition": {
    "StringEquals": {"g:SourceAccount": "<account-id>"},
    "StringLike": {"g:SourceUrn": "urn:fss:*"}
  }
}
```

---

## IAM Policy Examples

## Huawei Cloud IAM Policy Format

Huawei Cloud IAM uses a different action naming convention from AWS. Actions use lowercase service prefixes:

```
<service>:<resource>:<action>
```

Examples:
- `ecs:servers:list` (NOT `ecs:ListInstances`)
- `obs:bucket:GetBucket` (NOT `s3:GetBucket`)
- `vpc:vpcs:list` (NOT `vpc:DescribeVpcs`)

Always verify exact action names via `https://support.huaweicloud.com/usermanual-iam/iam_01_0001.html` or KooCLI `--help`.

## Read-Only Policies

### ECS Read-Only
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["ecs:servers:list", "ecs:servers:get", "ecs:*:list", "ecs:*:get"],
    "Resource": ["*"]
  }]
}
```

### OBS Read-Only (scoped bucket)
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["obs:bucket:Get*", "obs:bucket:List*", "obs:object:Get*"],
    "Resource": ["obs:*:*:bucket:my-bucket", "obs:*:*:bucket:my-bucket/*"]
  }]
}
```

### FunctionGraph Read-Only
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["functiongraph:function:getConfig", "functiongraph:function:list", "functiongraph:function:invoke", "functiongraph:trigger:list"],
    "Resource": ["*"]
  }]
}
```

## Full-Access (Scoped)

### RDS Operator
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["rds:*"],
    "Resource": ["*"],
    "Condition": {"StringEquals": {"g:ResourceTag/Environment": ["dev", "staging"]}}
  }]
}
```

### FunctionGraph Developer
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["functiongraph:function:*", "functiongraph:trigger:*", "functiongraph:runtime:list"],
    "Resource": ["*"]
  }]
}
```

### APIG Operator
```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["apig:instance:*", "apig:api:*", "apig:group:*", "apig:environment:*"],
    "Resource": ["*"]
  }]
}
```

## Best Practices

1. **Least privilege**: Start with empty policy, add only needed actions
2. **No `*` wildcard on Resource**: Scope to specific resources or use tag conditions
3. **Use Condition keys**: `g:RequestedRegion`, `g:ResourceTag`, `g:CurrentTime` for context-aware policies
4. **Separate policies per role**: Don't combine read and write in one policy

## Confused Deputy Protection

```json
{
  "Version": "1.1",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["ecs:*"],
    "Resource": ["*"],
    "Condition": {
      "StringEquals": {"g:SourceAccount": "0123456789"},
      "StringLike": {"g:SourceUrn": "urn:fss:*"}
    }
  }]
}
```
