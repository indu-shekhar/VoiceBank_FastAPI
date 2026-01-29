#!/bin/bash
# VoiceBank Microservices - Start Infrastructure Services
# Starts MongoDB, Redis, and RabbitMQ as direct processes

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"
DATA_DIR="$SERVICES_DIR/data"
LOG_DIR="$SERVICES_DIR/logs"
PID_DIR="$SERVICES_DIR/.pids"

echo "=========================================="
echo "Starting Infrastructure Services"
echo "=========================================="

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Create directories
mkdir -p "$DATA_DIR/mongodb"
mkdir -p "$DATA_DIR/rabbitmq"
mkdir -p "$LOG_DIR"
mkdir -p "$PID_DIR"

# Function to check if a port is in use
port_in_use() {
    lsof -i ":$1" &> /dev/null
}

# Function to wait for a service to be ready
wait_for_port() {
    local port=$1
    local service=$2
    local max_attempts=30
    local attempt=0
    
    while ! port_in_use "$port"; do
        attempt=$((attempt + 1))
        if [ $attempt -ge $max_attempts ]; then
            echo -e "${RED}✗ $service failed to start on port $port${NC}"
            return 1
        fi
        sleep 1
    done
    echo -e "${GREEN}✓ $service is ready on port $port${NC}"
    return 0
}

# ==================== MongoDB ====================
echo ""
echo "Starting MongoDB..."

if port_in_use 27017; then
    echo -e "${GREEN}✓ MongoDB already running on port 27017${NC}"
else
    # Clean up stale lock file if exists
    rm -f "$DATA_DIR/mongodb/mongod.lock" 2>/dev/null
    
    # Start MongoDB as background process
    mongod \
        --dbpath "$DATA_DIR/mongodb" \
        --logpath "$LOG_DIR/mongodb.log" \
        --logappend \
        --bind_ip 127.0.0.1 \
        --port 27017 \
        >> "$LOG_DIR/mongodb.log" 2>&1 &
    
    MONGO_PID=$!
    echo "$MONGO_PID" > "$PID_DIR/mongodb.pid"
    
    wait_for_port 27017 "MongoDB"
fi

# ==================== Redis ====================
echo ""
echo "Starting Redis..."

if port_in_use 6379; then
    echo -e "${GREEN}✓ Redis already running on port 6379${NC}"
else
    # Start Redis
    redis-server \
        --daemonize yes \
        --port 6379 \
        --bind 127.0.0.1 \
        --logfile "$LOG_DIR/redis.log" \
        --pidfile "$PID_DIR/redis.pid"
    
    wait_for_port 6379 "Redis"
fi

# ==================== RabbitMQ ====================
echo ""
echo "Starting RabbitMQ..."

if port_in_use 5672; then
    echo -e "${GREEN}✓ RabbitMQ already running on port 5672${NC}"
else
    RABBITMQ_HOME=$(brew --prefix rabbitmq 2>/dev/null)
    
    if [ -z "$RABBITMQ_HOME" ] || [ ! -d "$RABBITMQ_HOME" ]; then
        echo -e "${YELLOW}⚠ RabbitMQ not found. Install with: brew install rabbitmq${NC}"
    else
        export RABBITMQ_LOG_BASE="$LOG_DIR"
        export RABBITMQ_MNESIA_BASE="$DATA_DIR/rabbitmq"
        export RABBITMQ_PID_FILE="$PID_DIR/rabbitmq.pid"
        
        "$RABBITMQ_HOME/sbin/rabbitmq-server" -detached > /dev/null 2>&1 || true
        
        sleep 3
        if port_in_use 5672; then
            echo -e "${GREEN}✓ RabbitMQ is ready on port 5672${NC}"
        else
            echo -e "${YELLOW}⚠ RabbitMQ may still be starting. Check: lsof -i :5672${NC}"
        fi
    fi
fi

# ==================== Status ====================
echo ""
echo "=========================================="
echo "Infrastructure Status"
echo "=========================================="

check_status() {
    local name=$1
    local port=$2
    printf "  %-15s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${GREEN}● Running${NC}"
    else
        echo -e "${RED}● Not running${NC}"
    fi
}

check_status "MongoDB" 27017
check_status "Redis" 6379
check_status "RabbitMQ" 5672

echo ""
echo "Logs: $LOG_DIR/"
echo "Stop: ./scripts/stop-infra.sh"
echo ""
