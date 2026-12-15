# Deploying to AWS EC2 (Free plan)

## How a push becomes a deploy

```
git push main
   └─ GitHub Actions
        1. test    flake8 (all 5 apps) + migration check + pytest with ≥70% coverage
        2. build   Docker image → ghcr.io/official-noman/django-docker-aws-cicd:<sha>
        3. deploy  SSH into EC2 → docker compose pull + up → wait for /api/health/
```

The server runs [`docker-compose.prod.yml`](docker-compose.prod.yml):

- **Nginx** on port 80, serving the static files
- **Django + Gunicorn**
- **PostgreSQL 15**
- **Redis 7**

Everything runs on one instance. There's no RDS or load balancer, so it stays
inside the free credits.

**Until the 3 `EC2_*` secrets exist, the deploy job is skipped.** CI still
runs the tests and pushes the image.

---

## 1. Create the AWS account

1. Sign up at <https://aws.amazon.com/free> and choose the **Free plan**.
   - It includes up to $200 in credits and lasts 6 months.
   - AWS can't charge your card on this plan.
2. In the top-right corner, pick a region close to your users, such as
   **Asia Pacific (Mumbai) ap-south-1**. Keep using the same region for every step.

## 2. Launch the server (EC2 → Instances → Launch instance)

| Setting | Value |
|---|---|
| Name | `inventory-saas` |
| Image (AMI) | **Ubuntu Server 24.04 LTS** |
| Instance type | **t3.micro** (or t2.micro), the one marked *Free tier eligible* |
| Key pair | **Create new key pair** → RSA, `.pem` → save `inventory-saas.pem` safely |
| Network → Security group | Create one that allows: **SSH (22) from My IP** and **HTTP (80) from Anywhere** |
| Storage | **20 GiB gp3** |

Click **Launch instance**.

### Keep the IP fixed (recommended)

Go to **EC2 → Elastic IPs → Allocate**, then **Associate** it with the instance.

- Without this, the public IP changes every time you stop and start the
  instance, and you'd have to update the GitHub secret and `ALLOWED_HOSTS`.
- An Elastic IP costs the same as the auto-assigned one while it's attached.
- Release it if you delete the instance, because an unattached Elastic IP is still billed.

## 3. Prepare the server (one time)

From your PC (Git Bash or PowerShell), in the folder holding the `.pem` file:

```bash
ssh -i inventory-saas.pem ubuntu@<EC2-PUBLIC-IP>
```

On the server:

```bash
curl -fsSL https://raw.githubusercontent.com/official-noman/django-docker-aws-cicd/main/deploy/ec2-setup.sh | bash
exit   # log out once so the docker group applies
```

The script does three things:
- Installs Docker.
- Adds 2 GB of swap, since 1 GB of RAM is tight.
- Writes `/opt/inventory/.env` with a random `SECRET_KEY` and database
  password. These secrets exist only on the server.

## 4. Connect GitHub to the server

In the GitHub repo, go to **Settings → Secrets and variables → Actions →
New repository secret**, and add:

| Secret | Value |
|---|---|
| `EC2_HOST` | the public / Elastic IP |
| `EC2_USER` | `ubuntu` |
| `EC2_SSH_KEY` | the **entire** contents of `inventory-saas.pem`, including the `BEGIN`/`END` lines |

## 5. Deploy

Push any commit to `main`. Or open **Actions → CI/CD Pipeline → Run workflow**.

When it's green, open these URLs:

- `http://<EC2-IP>/api/health/`: should return `{"status": "healthy", ...}`
- `http://<EC2-IP>/api/docs/`: the Swagger UI
- `http://<EC2-IP>/admin/`

### Create an admin login

```bash
ssh -i inventory-saas.pem ubuntu@<EC2-IP>
cd /opt/inventory
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
```

---

## Day-to-day commands (on the server, in `/opt/inventory`)

```bash
docker compose -f docker-compose.prod.yml ps              # status
docker compose -f docker-compose.prod.yml logs -f web     # app logs
docker compose -f docker-compose.prod.yml restart web     # restart app
docker compose -f docker-compose.prod.yml exec db \
  pg_dump -U inventory devops_inventory > backup.sql      # database backup
```

**Roll back** to an earlier build by using the commit SHA from the Actions history:

```bash
IMAGE_TAG=<old-sha> docker compose -f docker-compose.prod.yml up -d web
```

(This works as long as you're logged in to GHCR, or the image is public.)

## Costs and limits

- One t3.micro running 24/7, with 20 GB of disk and a public IP, costs
  roughly **$13 a month**, which the free credits cover.
- **Don't add these:** RDS, a NAT Gateway, a Load Balancer or bigger
  instance types. They use up the credits quickly.
- **The Free plan ends after 6 months, or sooner if the credits run out.**
  Before then, either upgrade to a paid plan or download a backup with the
  `pg_dump` command above. If you don't upgrade, AWS eventually closes the
  account and deletes its data.
- **HTTPS:** the site runs on plain HTTP using the IP address, which is why
  `.env` has `COOKIE_SECURE=False`. With a domain, you can add Let's Encrypt
  and then set `COOKIE_SECURE=True`.
