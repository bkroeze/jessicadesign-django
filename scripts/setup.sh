#!/bin/bash

# Initial setup script for JessicaDesign Django application on mountain.local
# This script sets up the environment for the first time

set -e

# Configuration
DEPLOY_PATH="/opt/stacks/jessicadesign-django"  # Dockge-managed stack directory
SERVICE_NAME="jessicadesign-django"
BACKUP_DIR="/opt/backups/jessicadesign"
DOCKER_COMPOSE_FILE="docker-compose.yml"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    print_error "This script must be run as root (use sudo)"
    exit 1
fi

print_status "Starting initial setup for JessicaDesign Django application..."

# Create deployment directory
print_status "Creating deployment directory..."
mkdir -p "$DEPLOY_PATH"
cd "$DEPLOY_PATH"

# Install Docker if not present
if ! command -v docker &> /dev/null; then
    print_status "Installing Docker..."
    apt-get update
    apt-get install -y docker.io docker-compose-plugin
    systemctl enable docker
    systemctl start docker
else
    print_status "Docker is already installed"
fi

# Create backup directory
print_status "Creating backup directory..."
mkdir -p "$BACKUP_DIR"

# Clone the repository if it doesn't exist
if [ ! -d ".git" ]; then
    print_status "Cloning repository..."
    print_warning "Please update the git clone URL below with your actual repository URL"
    git clone https://github.com/0xbeedao/jessicadesign-django.git .
else
    print_status "Repository already exists, updating..."
    git fetch origin
    git checkout main
    git pull origin main
fi

# Create environment file if it doesn't exist
if [ ! -f ".env" ]; then
    print_status "Creating .env file with default values..."
    cat > .env << EOF
# Django settings
DJANGO_DEBUG=False
STAGING=True
DJANGO_SECRET=your-secret-key-here-change-this

# CORS/CSRF settings
CSRF_TRUSTED_ORIGINS=http://jd.barnlab.dev,https://jd.barnlab.dev
SESSION_COOKIE_DOMAIN=jd.barnlab.dev
SESSION_COOKIE_SECURE=True

# Optional: External services
# CLOUDFLARE_EMAIL=your-email@example.com
# CLOUDFLARE_TOKEN=your-token
# CLOUDFLARE_ZONE_ID=your-zone-id
# SENTRY_DSN=your-sentry-dsn

# Database (optional - uses SQLite by default)
# DATABASE_URL=sqlite:///jessicadesign.db
EOF
    
    print_warning "Please edit .env file and set a secure DJANGO_SECRET_KEY"
    print_warning "Run: nano $DEPLOY_PATH/.env"
fi

# Build and start the container
print_status "Building Docker image..."
docker compose build

print_status "Starting the application..."
docker compose up -d

# Wait for container to start
print_status "Waiting for application to start..."
sleep 30

# Check if service is running
if docker compose ps | grep -q "Up (healthy)"; then
    print_status "Setup completed successfully!"
    print_status "Application is running at: http://jd.barnlab.dev"
    print_status "Admin interface: http://jd.barnlab.dev/admin/"
    print_status "This stack is now managed by Dockge at $DEPLOY_PATH"
    
    # Show how to create superuser
    print_status "To create an admin user, run:"
    echo "  cd $DEPLOY_PATH"
    echo "  docker compose exec web uv run python manage.py createsuperuser"
else
    print_error "Setup failed! Checking logs..."
    docker compose logs
    exit 1
fi

print_status "Initial setup completed. You can now use the deploy.sh script for updates."