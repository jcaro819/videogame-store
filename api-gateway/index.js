const express = require('express');
const { createProxyMiddleware } = require('http-proxy-middleware');
const morgan = require('morgan');
const rateLimit = require('express-rate-limit');

const app = express();
app.use(express.json());
app.use(morgan('combined'));

// Simple JWT simulation middleware
const authMiddleware = (req, res, next) => {
  const token = req.headers['authorization'];
  const publicPaths = ['/health', '/api/catalog'];
  const isPublic = publicPaths.some(p => req.path.startsWith(p));
  if (isPublic || token === 'Bearer demo-token-123') return next();
  return res.status(401).json({ error: 'Unauthorized. Use: Bearer demo-token-123' });
};

// Rate limiting
const limiter = rateLimit({ windowMs: 60000, max: 100,
  message: { error: 'Too many requests' } });
app.use(limiter);
app.use(authMiddleware);

// Health check
app.get('/health', (req, res) => res.json({
  status: 'ok', service: 'api-gateway',
  routes: ['/api/catalog', '/api/inventory', '/api/orders']
}));

// Proxy routes
const CATALOG_URL   = process.env.CATALOG_SERVICE_URL   || 'http://catalog-service:8001';
const INVENTORY_URL = process.env.INVENTORY_SERVICE_URL || 'http://inventory-service:8002';
const ORDERS_URL    = process.env.ORDERS_SERVICE_URL    || 'http://orders-service:8003';

app.use('/api/catalog',   createProxyMiddleware({ target: CATALOG_URL,   changeOrigin: true,
  pathRewrite: { '^/api/catalog': '' } }));
app.use('/api/inventory', createProxyMiddleware({ target: INVENTORY_URL, changeOrigin: true,
  pathRewrite: { '^/api/inventory': '' } }));
app.use('/api/orders',    createProxyMiddleware({ target: ORDERS_URL,    changeOrigin: true,
  pathRewrite: { '^/api/orders': '' } }));

app.use((req, res) => res.status(404).json({ error: 'Route not found' }));

const PORT = process.env.PORT || 8000;
app.listen(PORT, () => console.log(`[api-gateway] Running on port ${PORT}`));
