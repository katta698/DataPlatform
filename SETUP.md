# Accounts

Nothing is installed locally. Both platforms are browser-based. Python is only
used to generate the dataset.

## Snowflake

Sign up at `signup.snowflake.com`. $400 of credits, no card.

Credits and the no-card position were observed at signup; the trial's
duration was not verified, so do not plan around a specific number of days.

Edition is chosen on the signup form. Enterprise is preferable but not
required: Standard caps Time Travel at 1 day, which is ample for reading a
version from earlier the same session. What Standard actually costs you is
Search Optimization Service, which is Enterprise-and-above and optional here.

When the credits or the trial period run out it stops. It cannot roll into a bill,
because there is no payment method attached.

## Databricks

Sign up for **Free Edition** at `databricks.com/learn/free-edition`. Databricks
describes it as a "serverless-only, quota-limited environment". Observed at
signup: no payment method, Unity Catalog present, personal access tokens
available, one serverless SQL warehouse.

## What not to do

**Do not sign up through AWS Marketplace, Azure Marketplace, or Azure Native
Snowflake.** Those bill through your cloud account, so they can charge you
without a separate decision. Direct signup cannot.

**Do not take the 14-day Databricks trial on your own AWS account.** It waives
Databricks' DBU charges only. AWS still bills the EC2 instances, EBS volumes
and NAT gateway the workspace creates — roughly $10–20/day for a forgotten
cluster, with no warning. Free Edition's compute runs in Databricks' account,
so this risk does not exist.

If a later exercise genuinely needs a customer-managed workspace, set an AWS
Budgets alarm at $10 before creating it.

## Known free-tier limits

| | Limit that will bite |
|---|---|
| Snowflake | $400 credits total. An XS warehouse is 1 credit/hour, billed per second with a 60-second minimum per start. Auto-suspend defaults to 10 min — drop it to 1. |
| Snowflake | No control over micro-partition size. Partition counts only get interesting above ~10 GB. |
| Databricks Free | Serverless only. No cluster sizing, no Photon toggle, no instance-type experiments. |
| Databricks Free | Compute quota per period. Repeated full-table `OPTIMIZE` runs on 50M rows will exhaust it. |
| Both | Mounting your own S3 bucket is awkward on free tiers. Data is uploaded into platform-managed storage instead. |

Set Snowflake auto-suspend to 60 seconds immediately after creating a
warehouse. An idle XS warehouse left running overnight is about 8 credits, or
2% of the trial.
