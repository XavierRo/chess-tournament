#!/bin/bash
# ============================================
# Deploy to Kubernetes
# ============================================
# Prérequis :
#   - kubectl configuré avec accès au cluster
#   - Images déjà poussées (voir build-push.sh)
#   - Secrets et ConfigMap personnalisés

set -e

echo "══════════════════════════════════════"
echo "  CIRAD Chess Open - K8s Deploy"
echo "══════════════════════════════════════"

echo ""
echo "♟ Creating namespace..."
kubectl apply -f k8s/00-namespace.yaml

echo ""
echo "♟ Creating secrets..."
kubectl apply -f k8s/01-secret.yaml

echo ""
echo "♟ Creating configmap..."
kubectl apply -f k8s/02-configmap.yaml

echo ""
echo "♟ Creating persistent volume..."
kubectl apply -f k8s/03-pvc.yaml

echo ""
echo "♟ Deploying backend..."
kubectl apply -f k8s/04-backend.yaml

echo ""
echo "♟ Deploying frontend..."
kubectl apply -f k8s/05-frontend.yaml

echo ""
echo "♟ Creating ingress..."
kubectl apply -f k8s/06-ingress.yaml

echo ""
echo "══════════════════════════════════════"
echo "  ✓ Deployment complete!"
echo ""
echo "  Check status:"
echo "    kubectl -n chess-tournament get pods"
echo "    kubectl -n chess-tournament get ingress"
echo ""
echo "  Logs:"
echo "    kubectl -n chess-tournament logs -l component=backend"
echo "    kubectl -n chess-tournament logs -l component=frontend"
echo ""
echo "  Restart after config change:"
echo "    kubectl -n chess-tournament rollout restart deployment chess-backend"
echo "    kubectl -n chess-tournament rollout restart deployment chess-frontend"
echo "══════════════════════════════════════"
