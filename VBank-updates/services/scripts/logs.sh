#!/bin/bash
# VoiceBank Microservices - View Logs
# Shows logs for services

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$SERVICES_DIR/logs"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

show_help() {
    echo "VoiceBank Microservices - Log Viewer"
    echo ""
    echo "Usage: ./scripts/logs.sh [service] [options]"
    echo ""
    echo "Services:"
    echo "  voice    - Voice Auth Service"
    echo "  face     - Face Auth Service"
    echo "  banking  - Banking Service"
    echo "  mongo    - MongoDB"
    echo "  redis    - Redis"
    echo "  rabbit   - RabbitMQ"
    echo "  all      - All service logs"
    echo ""
    echo "Options:"
    echo "  -f, --follow    Follow log output (like tail -f)"
    echo "  -n NUM          Show last NUM lines (default: 50)"
    echo ""
    echo "Examples:"
    echo "  ./scripts/logs.sh voice           # Show voice-auth logs"
    echo "  ./scripts/logs.sh banking -f      # Follow banking logs"
    echo "  ./scripts/logs.sh all -n 20       # Last 20 lines of all"
    echo ""
}

# Parse arguments
SERVICE=""
FOLLOW=false
LINES=50

while [[ $# -gt 0 ]]; do
    case $1 in
        voice)
            SERVICE="voice-auth-service"
            shift
            ;;
        face)
            SERVICE="face-auth-service"
            shift
            ;;
        banking)
            SERVICE="banking-service"
            shift
            ;;
        mongo|mongodb)
            SERVICE="mongodb"
            shift
            ;;
        redis)
            SERVICE="redis"
            shift
            ;;
        rabbit|rabbitmq)
            SERVICE="rabbitmq"
            shift
            ;;
        all)
            SERVICE="all"
            shift
            ;;
        -f|--follow)
            FOLLOW=true
            shift
            ;;
        -n)
            LINES="$2"
            shift 2
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

# Default to showing all if no service specified
if [ -z "$SERVICE" ]; then
    SERVICE="all"
fi

# Show logs
if [ "$SERVICE" == "all" ]; then
    echo "=========================================="
    echo "All Service Logs (last $LINES lines each)"
    echo "=========================================="
    
    for log_file in "$LOG_DIR"/*.log; do
        if [ -f "$log_file" ]; then
            echo ""
            echo -e "${GREEN}=== $(basename "$log_file") ===${NC}"
            tail -n "$LINES" "$log_file"
        fi
    done
    
    if [ "$FOLLOW" == "true" ]; then
        echo ""
        echo -e "${YELLOW}Following all logs (Ctrl+C to stop)...${NC}"
        tail -f "$LOG_DIR"/*.log
    fi
else
    LOG_FILE="$LOG_DIR/$SERVICE.log"
    
    if [ ! -f "$LOG_FILE" ]; then
        echo "Log file not found: $LOG_FILE"
        echo ""
        echo "Available logs:"
        ls -la "$LOG_DIR"/*.log 2>/dev/null || echo "  No log files found"
        exit 1
    fi
    
    echo "=========================================="
    echo "$SERVICE logs"
    echo "=========================================="
    echo ""
    
    if [ "$FOLLOW" == "true" ]; then
        tail -f "$LOG_FILE"
    else
        tail -n "$LINES" "$LOG_FILE"
    fi
fi
