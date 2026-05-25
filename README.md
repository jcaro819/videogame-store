# Almacén de Videojuegos - Arquitectura de Microservicios
**UNAB - Arquitectura de Software - Fase 2**

## Integrantes
- Juan Felipe Caro Niño
- Santiago Andrés Brito García
- Nicolas

## Repositorio
[Enlace al repositorio GitHub]

## Servicios
| Servicio | Puerto | Descripción |
|---|---|---|
| api-gateway | 8000 | Punto de entrada único, SSO simulado |
| catalog-service | 8001 | Catálogo de videojuegos |
| inventory-service | 8002 | Inventario físico y virtual |
| orders-service | 8003 | Órdenes y reservas |

## Levantar la solución
```bash
git clone <repo>
cd videogame-store
cp .env.example .env
docker compose up --build
```

## Probar
```bash
# Catálogo
curl http://localhost:8000/api/catalog/games

# Crear orden
curl -X POST http://localhost:8000/api/orders/orders \
  -H "Authorization: Bearer demo-token-123" \
  -H "Content-Type: application/json" \
  -d '{"user_id":1,"game_id":1,"quantity":1,"type":"physical","price_per_unit":59.99}'
```

## Detener
```bash
docker compose down
```
