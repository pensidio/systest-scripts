#!/bin/bash

# Define the job file and the number of iterations (optional)
JOB_FILE="jobs/venice_scale_job.py"
ITERATION=0


echo "Starting pyATS loop for $JOB_FILE..."

while true
do
    echo "--------------------------------------------------"
    echo "Running Iteration: $ITERATION"
    echo "--------------------------------------------------"

    versions="1.64.6-E-28 1.64.6-E-29"
    # Run the pyats command
    for version in $versions
    do
        pyats run job $JOB_FILE --firmware_version $version --include_category=trafficloss_upgrade --no_upload_upgrade_file

        # Capture the exit status of the last command
        # pyATS returns 0 for OK, 1 for Failed, 2 for Passed with Errors, etc.
        rc=$?

        if [ $rc -ne 0 ]; then
            echo "--------------------------------------------------"
            echo "FAILURE DETECTED on iteration $ITERATION"
            echo "pyATS exited with code: $rc"
            echo "Stopping loop."
            echo "--------------------------------------------------"
            exit $rc
        fi

        echo "Iteration $ITERATION passed. Continuing..."
        ((ITERATION++))
    done
    
    # Optional: Small sleep to let the system breathe/cleanup logs
    sleep 900
done
