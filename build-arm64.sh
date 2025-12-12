#!/bin/bash

# Build script for Raspberry Pi ARM64 Docker image
# This script builds a multi-platform image that works on both x86_64 and ARM64

echo "🐡 Building Plankton Detection Docker Image for Raspberry Pi"
echo "============================================================"

# Check if buildx is available
if ! docker buildx version &> /dev/null; then
    echo "❌ Docker buildx not found. Installing..."
    docker buildx install
fi

# Create builder instance if it doesn't exist
if ! docker buildx ls | grep -q "plankton-builder"; then
    echo "📦 Creating buildx builder instance..."
    docker buildx create --name plankton-builder --use
fi

# Use the builder
docker buildx use plankton-builder

# Bootstrap the builder
docker buildx inspect --bootstrap

echo ""
echo "🔨 Building multi-platform image (AMD64 + ARM64)..."
echo ""

# Build for both platforms
docker buildx build \
    --platform linux/amd64,linux/arm64 \
    -t plankton-detector:latest \
    --load \
    .

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Build successful!"
    echo ""
    echo "📋 Next steps:"
    echo "  1. Test locally: docker-compose up"
    echo "  2. Push to registry: docker push plankton-detector:latest"
    echo "  3. Deploy to Raspberry Pi"
    echo ""
else
    echo ""
    echo "❌ Build failed. Check the error messages above."
    exit 1
fi
