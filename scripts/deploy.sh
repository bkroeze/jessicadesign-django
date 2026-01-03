#!/bin/bash

# Deployment script for JessicaDesign Django application
# This script pulls the latest changes and restarts the Docker container

set -e  # Exit on any error

# Configuration
REMOTE_SERVER="mountain.local"
DEPLOY_PATH="/opt/stacks/jessicadesign-django"  # Dockge-managed stack directory
SERVICE_NAME="jessicadesign-django"
BACKUP_DIR="/opt/backups/jessicadesign"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if we're on the remote server
if [ "$(hostname)" = "$REMOTE_SERVER" ]; then
    print_status "Running on remote server $REMOTE_SERVER"
    cd "$DEPLOY_PATH"
    
    # Verify we're in the right directory
    if [ ! -f "docker-compose.yml" ]; then
        print_error "docker-compose.yml not found in $DEPLOY_PATH"
        print_error "Make sure this is a Dockge-managed stack directory"
        exit 1
    fi
    
    # Create backup of current database
    print_status "Creating backup of current database..."
    mkdir -p "$BACKUP_DIR"
    if [ -f "jessicadesign.db" ]; then
        cp jessicadesign.db "$BACKUP_DIR/jessicadesign_$(date +%Y%m%d_%H%M%S).db"
        print_status "Database backed up successfully"
    else
        print_warning "Database file not found, skipping backup"
    fi
    
    # Pull latest changes
    print_status "Pulling latest changes..."
    git fetch origin
    git checkout main
    git pull origin main
    
    # Build and restart container
    # Using 'docker compose' (modern syntax) - Dockge will detect these changes
    print_status "Building and restarting Docker container..."
    docker compose down
    docker compose build --no-cache
    docker compose up -d
    
    # Wait for service to be healthy
    print_status "Waiting for service to be healthy..."
    sleep 30
    
    # Check if service is running
    if docker compose ps | grep -q "Up (healthy)"; then
        print_status "Deployment successful! Service is healthy."
    else
        print_error "Deployment failed! Service is not healthy."
        docker compose logs
        exit 1
    fi
    
else
    print_status "Running on local machine, deploying to remote server..."
    
    # Get current branch
    CURRENT_BRANCH=$(git branch --show-current)
    
    if [ -z "$1" ]; then
        BRANCH="$CURRENT_BRANCH"
        print_warning "No branch specified, using current branch: $BRANCH"
    else
        BRANCH="$1"
    fi
    
    print_status "Deploying branch '$BRANCH' to $REMOTE_SERVER"
    
    # Push current branch if it hasn't been pushed
    print_status "Pushing branch to remote..."
    git push origin "$BRANCH"
    
    # SSH to remote server and run deployment
    ssh "$REMOTE_SERVER" << EOF
        set -e
        cd "$DEPLOY_PATH"
        
        # Verify directory
        if [ ! -f "docker-compose.yml" ]; then
            echo "ERROR: docker-compose.yml not found in $DEPLOY_PATH"
            echo "Make sure this is a Dockge-managed stack directory"
            exit 1
        fi
        
        # Create backup
        mkdir -p "$BACKUP_DIR"
        if [ -f "jessicadesign.db" ]; then
            cp jessicadesign.db "$BACKUP_DIR/jessicadesign_\$(date +%Y%m%d_%H%M%S).db"
        fi
        
        # Checkout and pull the branch
        git fetch origin
        git checkout "$BRANCH"
        git pull origin "$BRANCH"
        
        # Build and restart (using modern docker compose syntax)
        docker compose down
        docker compose build --no-cache
        docker compose up -d
        
        # Wait for health check
        sleep 30
        
        # Check status
        if docker compose ps | grep -q "Up (healthy)"; then
            echo "Deployment successful for branch '$BRANCH'!"
        else
            echo "Deployment failed for branch '$BRANCH'!"
            docker compose logs
            exit 1
        fi
EOF
    
    if [ $? -eq 0 ]; then
        print_status "Deployment completed successfully for branch '$BRANCH'!"
        print_status "Your application is now available at: http://jd.barnlab.dev"
        print_status "Dockge should automatically detect the stack changes"
    else
        print_error "Deployment failed!"
        exit 1
    fi
fi

print_status "Deployment process completed."