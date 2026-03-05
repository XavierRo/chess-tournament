#!/bin/bash
# ============================================
# Build & Push images vers Scaleway Registry
# ============================================
# Prérequis :
#   docker login rg.fr-par.scw.cloud/chess-tournament
#   (utiliser votre token Scaleway)

set -e

REGISTRY="rg.fr-par.scw.cloud/chess-tournament"
TAG="${1:-latest}"

echo "══════════════════════════════════════"
echo "  CIRAD Chess Open - Build & Push"
echo "  Registry: $REGISTRY"
echo "  Tag: $TAG"
echo "══════════════════════════════════════"

# Build backend
echo ""
echo "♟ Building backend..."
docker build -t "$REGISTRY/chess-backend:$TAG" ./backend

# Build frontend
echo ""
echo "♟ Building frontend..."
docker build -t "$REGISTRY/chess-frontend:$TAG" ./frontend

# Push
echo ""
echo "♟ Pushing backend..."
docker push "$REGISTRY/chess-backend:$TAG"

echo ""
echo "♟ Pushing frontend..."
docker push "$REGISTRY/chess-frontend:$TAG"

echo ""
echo "══════════════════════════════════════"
echo "  ✓ Images pushed successfully!"
echo ""
echo "  $REGISTRY/chess-backend:$TAG"
echo "  $REGISTRY/chess-frontend:$TAG"
echo ""
echo "  Next: kubectl apply -f k8s/"
echo "══════════════════════════════════════"
