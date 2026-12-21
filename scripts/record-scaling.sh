#!/usr/bin/env bash
# Records HPA status, replica counts and pod CPU every INTERVAL seconds.
# Usage: record-scaling.sh <duration-seconds> [interval-seconds]
DURATION=${1:-600}; INTERVAL=${2:-15}; NS=${NS:-microshop}
END=$(( $(date +%s) + DURATION ))
while [ "$(date +%s)" -lt "$END" ]; do
  echo "===== $(date '+%H:%M:%S') ====="
  kubectl -n "$NS" get hpa --no-headers 2>/dev/null | awk '{printf "HPA %-22s cpu=%-14s replicas=%s\n", $1, $3" "$4, $7}'
  kubectl -n "$NS" get deploy frontend product-service order-service --no-headers 2>/dev/null | awk '{printf "DEPLOY %-16s ready=%s\n", $1, $2}'
  kubectl -n "$NS" top pods --no-headers 2>/dev/null | grep -v postgres | awk '{printf "  %-42s %s %s\n", $1, $2, $3}'
  sleep "$INTERVAL"
done
