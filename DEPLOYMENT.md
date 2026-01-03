# Deployment Guide for JessicaDesign Django

This deployment setup enables you to deploy the JessicaDesign Django application to `jd.barnlab.dev` on `mountain.local` server using Docker and Dockge. The stack is managed at `/opt/stacks/jessicadesign-django` as per Dockge conventions.

## Quick Start

### Initial Setup (Run Once)

1. SSH into `mountain.local` as root
2. Clone the repository and run setup:
   ```bash
   git clone https://github.com/yourusername/jessicadesign-django.git /opt/stacks/jessicadesign-django
   cd /opt/stacks/jessicadesign-django
   sudo ./scripts/setup.sh
   ```
   
   **Note**: The path `/opt/stacks/jessicadesign-django` follows Dockge's convention for stack directories.

3. Configure environment variables:
   ```bash
   nano .env
   # Set DJANGO_SECRET to a secure value
   # Configure other variables as needed
   ```

4. Create Django superuser:
   ```bash
   just docker-manage createsuperuser
   ```

### Daily Deployment Workflow

From your development machine:

1. Make changes and commit them:
   ```bash
   git add .
   git commit -m "Your changes"
   git push origin main  # or your branch
   ```

2. Deploy to staging:
   ```bash
   # Deploy current branch
   just deploy
   
   # Deploy specific branch
   just deploy feature-branch
   ```

3. Verify deployment:
   ```bash
   # Check application logs
   ssh mountain.local "cd /opt/stacks/jessicadesign-django && just docker-logs"
   
   # Access admin interface
   # http://jd.barnlab.dev/admin/
   ```

## Architecture

### Docker Configuration
- **Dockerfile**: Multi-stage build with Python 3.13 slim
- **docker-compose.yml**: Service definition with port 8076:8000 mapping
- **Health checks**: Built-in health monitoring
- **Volume mounts**: Database and static files persisted at `/opt/stacks/jessicadesign-django/`
- **Dockge Integration**: Stack managed at `/opt/stacks/jessicadesign-django` (Dockge convention)

### Environment Variables
- `DJANGO_DEBUG=False` - Production mode
- `STAGING=True` - Staging environment flag
- `DJANGO_SECRET` - Secure secret key (REQUIRED)
- `CSRF_TRUSTED_ORIGINS` - Trusted domains for CSRF
- `SESSION_COOKIE_DOMAIN` - Cookie domain setting

### Security Features
- HSTS headers enabled
- XSS protection
- Content type sniffing protection
- Clickjacking protection
- Secure cookies (in production)

## Just Commands

### Local Development
```bash
just            # Run development server (8001)
just test        # Run tests
just static      # Collect static files
just check       # Django health check
```

### Docker Management
```bash
just docker-build    # Build Docker image
just docker-up      # Start containers
just docker-down    # Stop containers
just docker-logs    # View logs
just docker-shell   # SSH into container
```

### Deployment
```bash
just deploy         # Deploy current branch
just deploy branch  # Deploy specific branch
just setup          # Initial server setup (run once)
```

### Django Management in Docker
```bash
just docker-manage migrate          # Run migrations
just docker-manage createsuperuser # Create admin user
just docker-manage collectstatic    # Collect static files
```

## Troubleshooting

### Common Issues

1. **Container fails to start**
   ```bash
   ssh mountain.local "cd /opt/stacks/jessicadesign-django && just docker-logs"
   ```

2. **Database locked after failed deployment**
   ```bash
   ssh mountain.local "cd /opt/stacks/jessicadesign-django && sudo ./scripts/deploy.sh"
   # This creates a backup before redeployment
   ```

3. **Static files not loading**
   ```bash
   just docker-manage collectstatic --noinput
   just docker-down && just docker-up
   ```

### Backups

Database backups are automatically created before each deployment in:
```
/opt/backups/jessicadesign/jessicadesign_YYYYMMDD_HHMMSS.db
```

### Dockge Stack Management

The application is deployed as a Dockge stack at `/opt/stacks/jessicadesign-django`. Dockge will automatically detect changes to the `docker-compose.yml` file when you deploy updates. The deploy script uses `docker compose` commands directly in the stack directory, which Dockge can monitor.

### Monitoring

- Health checks run every 30 seconds
- Container restarts automatically if unhealthy
- Logs are available via `just docker-logs`

## Production Considerations

### HTTPS Setup
When ready for HTTPS:
1. Set `SECURE_SSL_REDIRECT=True` in environment
2. Update `CSRF_TRUSTED_ORIGINS` to use `https://`
3. Configure reverse proxy (nginx/apache) for SSL termination

### Database Migration
Always test migrations in staging:
```bash
just docker-manage migrate --dry-run
just docker-manage migrate
```

### Performance Tuning
- Monitor memory usage with `docker stats`
- Adjust gunicorn workers based on available RAM
- Consider using PostgreSQL for production database