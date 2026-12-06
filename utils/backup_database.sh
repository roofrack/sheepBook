#!/bin/bash

SOURCE_DB="flock.db"

# Generate timestamp (YYYY-MM-DD_HHMMSS)
TIMESTAMP=$(date +"%Y-%m-%d_%H%M%S")
BACKUP_FILE="backup_$TIMESTAMP.db"

# Run safe live backup
sqlite3 "$SOURCE_DB" ".backup '$BACKUP_FILE'"

echo "Backup saved to: $BACKUP_FILE"
