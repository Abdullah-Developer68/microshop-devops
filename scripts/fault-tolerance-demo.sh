#!/usr/bin/env bash
# Simulates the unexpected termination of application pods and shows self-healing.
set -u
NS=microshop; URL=http://$(minikube ip 2>/dev/null | grep -E '^[0-9.]+$' || echo 192.168.49.2):30080
echo "### Pods before failure"; kubectl -n $NS get pods -l 'app in (frontend,product-service)' -o wide
"$(dirname "$0")/availability-probe.sh" "$URL" 60 > /tmp/fault-probe.log &
PROBE=$!
sleep 3
VICTIM=$(kubectl -n $NS get pods -l app=frontend -o jsonpath='{.items[0].metadata.name}')
echo; echo "### $(date +%T) Force-killing pod $VICTIM (simulated crash)"
kubectl -n $NS delete pod "$VICTIM" --grace-period=0 --force
VICTIM2=$(kubectl -n $NS get pods -l app=product-service -o jsonpath='{.items[0].metadata.name}')
echo "### $(date +%T) Terminating the main gunicorn process (PID 1) inside $VICTIM2 (container crash -> restart)"
kubectl -n $NS exec "$VICTIM2" -- python -c "import os,signal; os.kill(1, signal.SIGTERM)" || true
for i in 1 2 3 4 5 6; do sleep 5; echo; echo "### $(date +%T) recovery check $i"; kubectl -n $NS get pods -l 'app in (frontend,product-service)'; done
wait $PROBE
echo; echo "### Availability while pods were failing:"; tail -1 /tmp/fault-probe.log
kubectl -n $NS get events --sort-by=.lastTimestamp | grep -E "Killing|Created|Started|SuccessfulCreate" | tail -10
