# PowerShell Build Script for Raspberry Pi ARM64 Docker Image
# This script builds a multi-platform image that works on both x86_64 and ARM64

Write-Host "🐡 Building Plankton Detection Docker Image for Raspberry Pi" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Check if Docker is running
try {
    docker version | Out-Null
} catch {
    Write-Host "❌ Docker is not running. Please start Docker Desktop." -ForegroundColor Red
    exit 1
}

# Check if buildx is available
$buildxVersion = docker buildx version 2>$null
if (-not $buildxVersion) {
    Write-Host "❌ Docker buildx not found. Please update Docker Desktop." -ForegroundColor Red
    exit 1
}

Write-Host "✅ Docker buildx is available" -ForegroundColor Green

# Create builder instance if it doesn't exist
$builderExists = docker buildx ls | Select-String "plankton-builder"
if (-not $builderExists) {
    Write-Host "📦 Creating buildx builder instance..." -ForegroundColor Yellow
    docker buildx create --name plankton-builder --use
} else {
    Write-Host "📦 Using existing builder instance..." -ForegroundColor Yellow
    docker buildx use plankton-builder
}

# Bootstrap the builder
Write-Host "🔧 Bootstrapping builder..." -ForegroundColor Yellow
docker buildx inspect --bootstrap

Write-Host ""
Write-Host "🔨 Building multi-platform image (AMD64 + ARM64)..." -ForegroundColor Cyan
Write-Host "⏳ This may take 10-20 minutes depending on your internet speed..." -ForegroundColor Yellow
Write-Host ""

# Build for both platforms
docker buildx build `
    --platform linux/amd64,linux/arm64 `
    -t plankton-detector:latest `
    --load `
    .

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "✅ Build successful!" -ForegroundColor Green
    Write-Host ""
    Write-Host "📋 Next steps:" -ForegroundColor Cyan
    Write-Host "  1. Test locally: docker-compose up" -ForegroundColor White
    Write-Host "  2. Push to registry: docker push plankton-detector:latest" -ForegroundColor White
    Write-Host "  3. Deploy to Raspberry Pi" -ForegroundColor White
    Write-Host ""
    Write-Host "🍓 To deploy to Raspberry Pi:" -ForegroundColor Cyan
    Write-Host "  1. Save image: docker save plankton-detector:latest | gzip > plankton-detector.tar.gz" -ForegroundColor White
    Write-Host "  2. Transfer: scp plankton-detector.tar.gz pi@raspberrypi.local:~/" -ForegroundColor White
    Write-Host "  3. Load on Pi: docker load < plankton-detector.tar.gz" -ForegroundColor White
    Write-Host "  4. Run: docker-compose up -d" -ForegroundColor White
    Write-Host ""
} else {
    Write-Host ""
    Write-Host "❌ Build failed. Check the error messages above." -ForegroundColor Red
    exit 1
}
