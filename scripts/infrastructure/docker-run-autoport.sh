#!/bin/sh
set -e

IMAGE=${1:-resoengine:latest}
CONTAINER_NAME=${2:-resoengine_auto}

# Remove existing container if it's present
if docker ps -a --format '{{.Names}}' | grep -Eq "^${CONTAINER_NAME}$"; then
	echo "Removing existing container ${CONTAINER_NAME}..."
	docker rm -f ${CONTAINER_NAME} >/dev/null 2>&1 || true
fi

# Run container detached with random host port mapping for container 8000
# Run container in detached mode with random host port to avoid host port conflicts
CID=$(docker run -d -P --name "$CONTAINER_NAME" -e APP_MODE=server "$IMAGE")

# Wait for mapping to be created
sleep 1

# Get host port mapped to container port 8000
HOST_PORT=$(docker port "$CID" 8000/tcp | sed 's/.*://')

echo "Container started: $CID"
echo "Host port mapped: $HOST_PORT"
echo "To hit the API: curl http://localhost:$HOST_PORT/status"

docker ps --filter "id=$CID" --format "table {{.ID}}\t{{.Image}}\t{{.Names}}\t{{.Ports}}"
