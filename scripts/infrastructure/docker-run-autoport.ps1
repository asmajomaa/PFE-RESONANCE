param(
    [string]$Image = "resoengine:latest",
    [string]$ContainerName = "resoengine_auto"
)

# Run docker container with random host port mapping for container port 8000
# Remove previous container with same name if any
$existing = docker ps -aq -f "name=$ContainerName"
if ($existing) {
    docker rm -f $ContainerName | Out-Null
}

$cid = docker run -d -P --name $ContainerName -e APP_MODE=server $Image
Start-Sleep -Seconds 1

# Get mapping
$mapping = docker port $cid 8000/tcp
if ($mapping -match ":(\d+)") {
    $hostPort = $Matches[1]
}
else {
    $hostPort = "unknown"
}

Write-Output "Container started: $cid"
Write-Output "Host port mapped: $hostPort"
Write-Output "To hit the API: curl http://localhost:$hostPort/status"

# Show docker ps filtered
docker ps --filter "id=$cid" --format "table {{.ID}}\t{{.Image}}\t{{.Names}}\t{{.Ports}}"
