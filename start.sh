#!/bin/bash

# 1. Environment Setup
export PYTHONPATH=$PYTHONPATH:$(pwd)
export DATA_DIR=$(pwd)/data

# Ensure data directory exists
mkdir -p $DATA_DIR/claim_packages_ready_for_filing
mkdir -p $DATA_DIR/claim_packages_archived

# 2. Check Dependencies
if ! command -v uvicorn &> /dev/null; then
    echo "Installing uvicorn..."
    pip install uvicorn
fi

# 3. Initialize Database
echo "Initializing Database..."
python3 app/db/init_db.py

# 4. Start Server
echo "Starting ScanLily Automation Server..."
# Run in background or foreground depending on use case.
# For interactive debugging here, running in background allows us to curl it.
nohup python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > system.log 2>&1 &

echo "Server launching. Check system.log for details."
