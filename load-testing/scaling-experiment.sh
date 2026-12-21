#!/usr/bin/env bash
# Compares application performance BEFORE and AFTER horizontal scaling under the same workload.
#   Phase A - "before scaling": HPA removed, frontend + product-service pinned to 1 replica
#   Phase B - "after scaling" : HPA re-applied (2..6 replicas) and allowed to scale out under load
# Both phases run the same Locust workload (USERS concurrent shoppers) against the frontend NodePort.
# Usage: scaling-experiment.sh [users] [phase-seconds]
set -euo pipefail
USERS=${1:-50}; SECS=${2:-240}
NS=microshop
REPO=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$HOME/experiment}; mkdir -p "$OUT"
APP=http://$(minikube ip 2>/dev/null | grep -E '^[0-9.]+$' || echo 192.168.49.2):30080

locust_run() {   # $1 = phase name
  docker run --rm --network host --user "$(id -u):$(id -g)" \
    -v "$REPO/load-testing:/mnt/locust:ro" -v "$OUT:/mnt/out" \
    -e LOAD_PROFILE=high -e HIGH_USERS="$USERS" -e DURATION_SECONDS="$SECS" \
    locustio/locust:2.32.4 -f /mnt/locust/locustfile.py --headless --host "$APP" \
    --csv "/mnt/out/$1" --csv-full-history --html "/mnt/out/$1.html" --only-summary --exit-code-on-error 0 > "$OUT/$1-locust.log" 2>&1
}

echo "### Phase A: BEFORE scaling (HPA disabled, 1 replica each) - ${USERS} users for ${SECS}s"
kubectl -n $NS delete hpa frontend-hpa product-service-hpa --ignore-not-found
kubectl -n $NS scale deploy/frontend deploy/product-service --replicas=1
kubectl -n $NS rollout status deploy/frontend --timeout=120s
kubectl -n $NS rollout status deploy/product-service --timeout=120s
sleep 20
"$REPO/scripts/record-scaling.sh" "$SECS" 20 > "$OUT/phaseA-scaling.log" &
locust_run phaseA-before-scaling
wait
kubectl -n $NS get deploy frontend product-service

echo "### cool-down 60s"; sleep 60

echo "### Phase B: AFTER scaling (HPA enabled, 2..6 replicas) - ${USERS} users for ${SECS}s"
kubectl apply -f "$REPO/k8s/07-hpa.yaml"
"$REPO/scripts/record-scaling.sh" "$SECS" 20 > "$OUT/phaseB-scaling.log" &
locust_run phaseB-after-scaling
wait
kubectl -n $NS get hpa
kubectl -n $NS get deploy frontend product-service

python3 "$REPO/load-testing/summarize.py" "$OUT/phaseA-before-scaling" "$OUT/phaseB-after-scaling" | tee "$OUT/comparison.txt"
