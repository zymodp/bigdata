#!/bin/bash
set -euo pipefail

SPARK_MASTER_PORT="${SPARK_MASTER_PORT:-7077}"
SPARK_MASTER_WEBUI_PORT="${SPARK_MASTER_WEBUI_PORT:-8080}"
SPARK_WORKER_WEBUI_PORT="${SPARK_WORKER_WEBUI_PORT:-8080}"
SPARK_MASTER="${SPARK_MASTER:-spark://spark-master:7077}"
SPARK_WORKLOAD="${SPARK_WORKLOAD:-master}"
SPARK_LOG_DIR="${SPARK_LOG_DIR:-/opt/spark/logs}"
SPARK_MASTER_LOG="${SPARK_MASTER_LOG:-${SPARK_LOG_DIR}/spark-master.out}"
SPARK_WORKER_LOG="${SPARK_WORKER_LOG:-${SPARK_LOG_DIR}/spark-worker.out}"

mkdir -p "${SPARK_LOG_DIR}"
touch "${SPARK_MASTER_LOG}" "${SPARK_WORKER_LOG}"
ln -sf /dev/stdout "${SPARK_MASTER_LOG}"
ln -sf /dev/stdout "${SPARK_WORKER_LOG}"

if [ "${SPARK_WORKLOAD}" = "master" ]; then
    export SPARK_MASTER_HOST="${SPARK_MASTER_HOST:-$(hostname)}"
    exec /opt/spark/bin/spark-class org.apache.spark.deploy.master.Master \
        --host "${SPARK_MASTER_HOST}" \
        --port "${SPARK_MASTER_PORT}" \
        --webui-port "${SPARK_MASTER_WEBUI_PORT}"
elif [ "${SPARK_WORKLOAD}" = "worker" ]; then
    exec /opt/spark/bin/spark-class org.apache.spark.deploy.worker.Worker \
        --webui-port "${SPARK_WORKER_WEBUI_PORT}" \
        "${SPARK_MASTER}"
elif [ "${SPARK_WORKLOAD}" = "submit" ]; then
    exec /bin/bash
else
    echo "Undefined workload type: ${SPARK_WORKLOAD}" >&2
    exit 1
fi
